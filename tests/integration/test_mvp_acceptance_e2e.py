"""End-to-End MVP acceptance tests covering PRD Section 26 criteria."""

from __future__ import annotations

import json
import re
from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import Settings
from backend.core.database import DatabaseManager
from backend.core.exceptions import ValidationError
from backend.core.migrations import apply_migrations
from backend.main import create_app
from backend.seeds.demo_data import assert_demo_mode, load_demo_dataset
from backend.version import APP_VERSION


def _setup_account(client: TestClient, username: str = "mvp_user", password: str = "LifeOS#Mvp2026") -> dict[str, str]:
    res = client.post(
        "/api/auth/setup",
        json={"username": username, "password": password, "display_name": "MVP User"},
    )
    assert res.status_code == 201
    return {"X-CSRF-Token": res.json()["csrf_token"]}


def _login_account(client: TestClient, username: str = "mvp_user", password: str = "LifeOS#Mvp2026") -> dict[str, str]:
    res = client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200
    return {"X-CSRF-Token": res.json()["csrf_token"]}


def test_restart_persistence_offline_shell_and_diagnostics(isolated_settings: Settings) -> None:
    """Verify PRD criteria: restart persistence, offline shell assets, FA/EN + Light/Dark, deterministic offline operation."""
    # Session 1: setup, create rich data across modules, verify offline assets & diagnostics
    app1 = create_app(isolated_settings)
    with TestClient(app1) as c1:
        health = c1.get("/api/system/health")
        assert health.status_code == 200
        assert health.json()["app_version"] == APP_VERSION
        assert health.json()["database_connected"] is True

        # Offline PWA shell & zero external CDNs
        index_res = c1.get("/")
        assert index_res.status_code == 200
        assert 'lang="fa"' in index_res.text
        assert 'dir="rtl"' in index_res.text
        assert "http://" not in index_res.text
        assert "https://" not in index_res.text

        sw_res = c1.get("/sw.js")
        assert sw_res.status_code == 200
        assert f'lifeos-shell-v{APP_VERSION}' in sw_res.text
        match = re.search(r"const SHELL_ASSETS\s*=\s*(\[[\s\S]*?\]);", sw_res.text)
        assert match is not None
        shell_assets = json.loads(match.group(1))
        assert len(shell_assets) >= 20
        for asset_url in shell_assets:
            asset_res = c1.get(asset_url)
            assert asset_res.status_code == 200, f"Shell asset failed to load: {asset_url}"

        headers = _setup_account(c1)

        # Create entities offline with zero AI configuration
        goal = c1.post(
            "/api/goals",
            json={"title": "Complete Thesis", "horizon": "mid_term", "category_id": "cat_study"},
            headers=headers,
        )
        assert goal.status_code == 201
        goal_id = goal.json()["id"]

        project = c1.post(
            "/api/projects",
            json={"name": "Research Prototype", "mode": "advanced", "goal_id": goal_id, "category_id": "cat_projects"},
            headers=headers,
        )
        assert project.status_code == 201
        project_id = project.json()["id"]

        task = c1.post(
            "/api/tasks",
            json={
                "title": "Benchmark Local SQLite",
                "category_id": "cat_work",
                "priority": "high",
                "estimated_minutes": 45,
                "goal_id": goal_id,
                "project_id": project_id,
            },
            headers=headers,
        )
        assert task.status_code == 201
        task_id = task.json()["id"]

        tlog = c1.post(
            f"/api/tasks/{task_id}/time-logs",
            json={"duration_minutes": 30},
            headers=headers,
        )
        assert tlog.status_code == 201

        habit = c1.post(
            "/api/habits",
            json={"title": "Exercise", "habit_type": "simple", "category_id": "cat_personal"},
            headers=headers,
        )
        assert habit.status_code == 201
        habit_id = habit.json()["id"]

        note = c1.post(
            "/api/notes",
            json={"title": "Architecture Decision", "content": "WAL mode enabled", "linked_task_id": task_id},
            headers=headers,
        )
        assert note.status_code == 201
        note_id = note.json()["id"]

        inbox = c1.post(
            "/api/inbox",
            json={"title": "Quick Idea", "item_type": "idea"},
            headers=headers,
        )
        assert inbox.status_code == 201

        # Deterministic scheduler, dashboard, and reports work without AI
        suggest = c1.post(
            "/api/calendar/schedule/suggest",
            json={"horizon_days": 5, "daily_energy": "medium"},
            headers=headers,
        )
        assert suggest.status_code == 200
        assert suggest.json()["requires_confirmation"] is True

        dash = c1.get("/api/dashboard/summary")
        assert dash.status_code == 200
        assert dash.json()["day_summary"]["today_tasks_total"] >= 0

        rep = c1.get("/api/reports/overview", params={"period": "weekly"})
        assert rep.status_code == 200
        assert rep.json()["current"]["total_minutes_logged"] == 30

        # Bilingual & theme toggles preserve user data
        en_dark = c1.put(
            "/api/settings",
            json={"general": {"language": "en"}, "appearance": {"theme": "dark"}},
            headers=headers,
        )
        assert en_dark.status_code == 200
        assert en_dark.json()["general"]["language"] == "en"
        assert en_dark.json()["appearance"]["theme"] == "dark"

        # Unified error JSON check
        missing = c1.get("/api/tasks/nonexistent-task-id")
        assert missing.status_code == 404
        assert "code" in missing.json()["error"]
        assert "message" in missing.json()["error"]

        diag1 = c1.get("/api/system/diagnostics")
        assert diag1.status_code == 200
        d1_body = diag1.json()
        assert d1_body["app_version"] == APP_VERSION
        assert d1_body["demo_mode"] is False
        assert d1_body["db_size_bytes"] > 0
        assert d1_body["counts"]["tasks"] == 1
        assert d1_body["counts"]["goals"] == 1
        assert d1_body["counts"]["projects"] == 1
        assert d1_body["counts"]["habits"] == 1
        assert d1_body["counts"]["notes"] == 1

    # Session 2: brand new app lifespan simulating process restart against same local SQLite DB
    app2 = create_app(isolated_settings)
    with TestClient(app2) as c2:
        status = c2.get("/api/auth/status").json()
        assert status["is_configured"] is True
        assert status["authenticated"] is False

        _login_account(c2)

        assert c2.get(f"/api/tasks/{task_id}").json()["title"] == "Benchmark Local SQLite"
        assert c2.get(f"/api/goals/{goal_id}").json()["title"] == "Complete Thesis"
        assert c2.get(f"/api/projects/{project_id}").json()["name"] == "Research Prototype"
        assert c2.get(f"/api/habits/{habit_id}").json()["title"] == "Exercise"
        assert c2.get(f"/api/notes/{note_id}").json()["title"] == "Architecture Decision"

        settings_after = c2.get("/api/settings").json()
        assert settings_after["general"]["language"] == "en"
        assert settings_after["appearance"]["theme"] == "dark"

        diag2 = c2.get("/api/system/diagnostics").json()
        assert diag2["counts"] == d1_body["counts"]


def test_backup_and_restore_persists_across_restart(isolated_settings: Settings) -> None:
    """Verify full backup creation, verification, destructive delete recovery, and restart durability."""
    app1 = create_app(isolated_settings)
    with TestClient(app1) as c1:
        headers = _setup_account(c1)
        task = c1.post("/api/tasks", json={"title": "Critical Task"}, headers=headers).json()

        bk = c1.post(
            "/api/backup/create",
            json={"destination_type": "local", "include_attachments": True},
            headers=headers,
        )
        assert bk.status_code == 201
        backup_id = bk.json()["id"]

        ver = c1.post("/api/backup/verify", json={"backup_id": backup_id}, headers=headers)
        assert ver.status_code == 200
        assert ver.json()["valid"] is True

        # Delete the critical task, then recover via restore
        assert c1.delete(f"/api/tasks/{task['id']}", headers=headers).status_code == 200
        assert c1.get(f"/api/tasks/{task['id']}").status_code == 404

        restored = c1.post("/api/backup/restore", json={"backup_id": backup_id}, headers=headers)
        assert restored.status_code == 200
        assert restored.json()["status"] == "restored"

    app2 = create_app(isolated_settings)
    with TestClient(app2) as c2:
        _login_account(c2)
        recovered = c2.get(f"/api/tasks/{task['id']}")
        assert recovered.status_code == 200
        assert recovered.json()["title"] == "Critical Task"


def test_demo_seeder_guard_and_strict_isolation(tmp_path: Path) -> None:
    """Ensure demo seeder refuses non-demo production settings and keeps demo DB isolated."""
    prod_settings = Settings(env="production", demo_mode=False, data_dir=tmp_path / "shared")
    try:
        assert_demo_mode(prod_settings)
    except ValidationError as exc:
        assert exc.code == "demo_mode_required"
    else:  # pragma: no cover
        raise AssertionError("Expected ValidationError when demo_mode=False in production.")

    real_settings = Settings(env="test", demo_mode=False, data_dir=tmp_path / "shared")
    real_settings.ensure_directories()
    real_db = DatabaseManager(real_settings.effective_db_path)
    apply_migrations(real_db, real_settings.migrations_dir)

    demo_settings = Settings(env="development", demo_mode=True, data_dir=tmp_path / "shared")
    demo_settings.ensure_directories()
    demo_db = DatabaseManager(demo_settings.effective_db_path)
    apply_migrations(demo_db, demo_settings.migrations_dir)

    counts = load_demo_dataset(demo_db, demo_settings)
    assert counts == {"goals": 1, "projects": 1, "tasks": 1, "habits": 1, "notes": 1, "inbox": 1}

    # Verify demo DB lives separately and real DB remains completely empty
    assert demo_settings.effective_db_path != real_settings.effective_db_path
    with real_db.connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM tasks;").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM goals;").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM projects;").fetchone()[0] == 0
