"""Unit tests for Windows Companion toast builder, startup store, tray controller, and poller."""

from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pytest

from backend.config import Settings
from backend.core.database import utc_now
from backend.core.timezone import format_utc_iso
from backend.main import create_app
from companion.app import LifeOSCompanion
from companion.notifications import build_toast_powershell_script, send_windows_toast
from companion.startup import build_startup_command, get_startup_status, set_startup_enabled
from companion.tray import TrayController


class InMemoryStartupStore:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def get_value(self, name: str) -> str | None:
        return self.values.get(name)

    def set_value(self, name: str, command: str) -> None:
        self.values[name] = command

    def delete_value(self, name: str) -> bool:
        return self.values.pop(name, None) is not None


def test_toast_xml_escaping_sound_and_resilience() -> None:
    script_loud = build_toast_powershell_script("Task <A & B>", "Due > now", sound_enabled=True)
    assert "Task &lt;A &amp; B&gt;" in script_loud
    assert "Due &gt; now" in script_loud
    assert 'silent="true"' not in script_loud

    script_silent = build_toast_powershell_script("Quiet", "Body", sound_enabled=False)
    assert '<audio silent="true"/>' in script_silent

    assert send_windows_toast("Ok", "Body", runner=lambda _enc: 0) is True
    assert send_windows_toast("Fail", "Body", runner=lambda _enc: 1) is False

    def boom(_enc: str) -> int:
        raise RuntimeError("ps error")

    assert send_windows_toast("Err", "Body", runner=boom) is False


def test_startup_registration_and_tray_controller(tmp_path: Path) -> None:
    store = InMemoryStartupStore()
    assert get_startup_status(store)["enabled"] is False

    enabled_res = set_startup_enabled(True, store=store, project_root=tmp_path)
    assert enabled_res["enabled"] is True
    assert "companion" in enabled_res["command"]
    assert build_startup_command(project_root=tmp_path).endswith('app.py"')

    disabled_res = set_startup_enabled(False, store=store)
    assert disabled_res["enabled"] is False

    opened: list[str] = []
    checked: list[bool] = []
    quitted: list[bool] = []
    ctrl = TrayController(
        base_url="http://127.0.0.1:8420/",
        open_url_fn=lambda url: opened.append(url) or True,
        on_check_now=lambda: checked.append(True),
        on_quit=lambda: quitted.append(True),
    )
    ctrl.open_lifeos()
    assert opened == ["http://127.0.0.1:8420/"]
    assert ctrl.toggle_pause() is True
    assert ctrl.toggle_pause() is False
    ctrl.check_notifications_now()
    assert checked == [True]
    ctrl.quit()
    assert quitted == [True]


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI vault test requires win32")
def test_companion_poll_once_delivers_and_acknowledges_notifications(tmp_path: Path) -> None:
    from datetime import timedelta
    from fastapi.testclient import TestClient

    settings = Settings(env="test", data_dir=tmp_path / "lifeos_data")
    app = create_app(settings)

    with TestClient(app) as tc:
        # Setup user and create a task with a past-due reminder
        setup = tc.post("/api/auth/setup", json={"username": "admin", "password": "LifeOS#Password1"})
        csrf = setup.json()["csrf_token"]
        past_rem = format_utc_iso(utc_now() - timedelta(minutes=2))
        tc.post(
            "/api/tasks",
            json={
                "title": "Companion Alert Task",
                "reminders": [{"remind_at_utc": past_rem, "channel": "windows"}],
            },
            headers={"X-CSRF-Token": csrf},
        )

        # Bridge companion HTTP calls directly to the FastAPI ASGI app via TestClient
        delivered_toasts: list[tuple[str, str, bool]] = []

        def fake_toast(title: str, body: str, sound_enabled: bool = True) -> bool:
            delivered_toasts.append((title, body, sound_enabled))
            return True

        companion = LifeOSCompanion(
            settings=settings,
            http_client=tc,  # type: ignore[arg-type]
            toast_fn=fake_toast,
        )
        try:
            count = companion.poll_once()
            assert count >= 1
            assert any(t[0] == "Companion Alert Task" for t in delivered_toasts)

            # Second poll returns 0 because items were acknowledged
            assert companion.poll_once() == 0
        finally:
            companion.stop()
