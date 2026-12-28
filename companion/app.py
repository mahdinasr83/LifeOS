"""Windows Companion background supervisor: manages Backend lifecycle & browser-independent alerts."""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
import threading
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.config import Settings, get_settings
from backend.core.security import SecretVault
from backend.modules.notifications.service import ensure_companion_ipc_token
from companion.notifications import send_windows_toast
from companion.tray import TrayController, run_win32_tray

logger = logging.getLogger("lifeos.companion")


class LifeOSCompanion:
    """Supervises the local FastAPI backend and dispatches Windows Toast notifications."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        poll_interval_seconds: int = 30,
        http_client: httpx.Client | None = None,
        toast_fn=send_windows_toast,
    ) -> None:
        self.settings = settings or get_settings()
        self.settings.ensure_directories()
        self.base_url = f"http://{self.settings.host}:{self.settings.port}"
        self.poll_interval_seconds = max(5, poll_interval_seconds)
        self.vault = SecretVault(self.settings.vault_dir)
        self._client = http_client or httpx.Client(base_url=self.base_url, timeout=5.0)
        self._owns_client = http_client is None
        self._toast_fn = toast_fn
        self._backend_proc: subprocess.Popen | None = None
        self.stop_event = threading.Event()
        self.controller = TrayController(
            base_url=f"{self.base_url}/",
            on_check_now=self.poll_once,
            on_quit=self.stop,
        )

    def is_backend_healthy(self) -> bool:
        try:
            res = self._client.get("/api/system/health")
            healthy = res.status_code == 200 and res.json().get("status") == "ok"
            self.controller.backend_healthy = healthy
            return healthy
        except Exception:
            self.controller.backend_healthy = False
            return False

    def ensure_backend_running(self) -> bool:
        """Start the local FastAPI server if it is not already listening."""
        if self.is_backend_healthy():
            return True

        if self._backend_proc is not None and self._backend_proc.poll() is None:
            return False

        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self._backend_proc = subprocess.Popen(
            [
                sys.executable,
                str(PROJECT_ROOT / "run_lifeos.py"),
                "--host",
                self.settings.host,
                "--port",
                str(self.settings.port),
            ],
            cwd=str(PROJECT_ROOT),
            creationflags=creation_flags,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        logger.info("Launched managed LifeOS backend process (pid=%s)", self._backend_proc.pid)
        return False

    def poll_once(self) -> int:
        """Fetch due notifications from Backend via DPAPI token and deliver Windows Toasts."""
        if self.controller.paused:
            return 0
        if not self.is_backend_healthy():
            return 0

        token = ensure_companion_ipc_token(self.vault)
        try:
            res = self._client.get(
                "/api/notifications/companion/pending",
                headers={"X-Companion-Token": token},
            )
            if res.status_code != 200:
                return 0
            payload = res.json()
        except Exception as exc:
            logger.warning("Failed to poll notifications: %s", exc)
            return 0

        sound_enabled = bool(payload.get("sound_enabled", True))
        items = payload.get("notifications", [])
        if not items:
            return 0

        delivered_ids: list[str] = []
        for item in items:
            ok = self._toast_fn(
                item["title"],
                item.get("body", ""),
                sound_enabled=sound_enabled,
            )
            if ok:
                delivered_ids.append(item["id"])

        if delivered_ids:
            try:
                self._client.post(
                    "/api/notifications/companion/ack",
                    json={"notification_ids": delivered_ids, "delivered_via": "windows"},
                    headers={"X-Companion-Token": token},
                )
            except Exception as exc:
                logger.warning("Failed to acknowledge notifications: %s", exc)

        return len(delivered_ids)

    def _background_loop(self) -> None:
        while not self.stop_event.is_set():
            self.ensure_backend_running()
            self.poll_once()
            self.stop_event.wait(self.poll_interval_seconds)

    def run(self, *, headless: bool = False) -> None:
        worker = threading.Thread(target=self._background_loop, daemon=True)
        worker.start()
        try:
            if headless or sys.platform != "win32":
                while not self.stop_event.is_set():
                    self.stop_event.wait(0.5)
            else:
                run_win32_tray(self.controller, self.stop_event)
        finally:
            self.stop()

    def stop(self) -> None:
        self.stop_event.set()
        if self._backend_proc is not None and self._backend_proc.poll() is None:
            self._backend_proc.terminate()
            try:
                self._backend_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._backend_proc.kill()
        if self._owns_client:
            self._client.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="LifeOS Windows Companion Service")
    parser.add_argument("--headless", action="store_true", help="Run without Windows System Tray icon")
    parser.add_argument("--once", action="store_true", help="Run one poll cycle and exit")
    parser.add_argument("--interval", type=int, default=30, help="Poll interval in seconds")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    companion = LifeOSCompanion(poll_interval_seconds=args.interval)
    if args.once:
        companion.poll_once()
        companion.stop()
        return

    try:
        companion.run(headless=args.headless)
    except KeyboardInterrupt:
        companion.stop()


if __name__ == "__main__":
    main()
