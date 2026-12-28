"""Integration tests for Dashboard, Quick Add, Analytics, Weekly Review, Achievements, and Backup/Restore."""

from __future__ import annotations

import zipfile
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import Settings
from backend.core.database import utc_now
from backend.core.timezone import format_utc_iso


def _auth_headers(client: TestClient) -> dict[str, str]:
    res = client.post(
        "/api/auth/setup",
        json={"username": "admin", "password": "LifeOS#Password1"},
    )
    assert res.status_code == 201
    return {"X-CSRF-Token": res.json()["csrf_token"]}


def test_dashboard_summary_quick_add_and_widget_personalization(client: TestClient) -> None:
    headers = _auth_headers(client)

    # Quick-add task, note, and event
    assert client.post(
        "/api/dashboard/quick-add",
        json={"kind": "task", "title": "Quick Task", "priority": "high", "deadline_utc": format_utc_iso(utc_now())},
        headers=headers,
    ).status_code == 201
    assert client.post(
        "/api/dashboard/quick-add",
        json={"kind": "note", "title": "Quick Thought"},
        headers=headers,
    ).status_code == 201
    ev_start = format_utc_iso(utc_now() + timedelta(hours=2))
    ev_end = format_utc_iso(utc_now() + timedelta(hours=3))
    assert client.post(
        "/api/dashboard/quick-add",
        json={"kind": "event", "title": "Quick Sync", "start_at_utc": ev_start, "end_at_utc": ev_end},
        headers=headers,
    ).status_code == 201

    summary = client.get("/api/dashboard/summary").json()
    assert summary["day_summary"]["today_tasks_total"] >= 1
    assert len(summary["upcoming_events"]) == 1
    assert len(summary["widgets"]) == 10

    # Customize widgets (hide ai_suggestions)
    reordered = [
        {"id": w["id"], "visible": (False if w["id"] == "ai_suggestions" else w["visible"]), "order": w["order"]}
        for w in summary["widgets"]
    ]
    w_res = client.put("/api/dashboard/widgets", json={"widgets": reordered}, headers=headers)
    assert w_res.status_code == 200
    assert [w for w in w_res.json() if w["id"] == "ai_suggestions"][0]["visible"] is False


def test_analytics_periodic_reports_weekly_review_and_achievements(client: TestClient) -> None:
    headers = _auth_headers(client)

    # Create & complete a goal + task with estimated vs 75m logged actual time
    goal = client.post(
        "/api/goals",
        json={"title": "Ship Analytics", "horizon": "short_term", "status": "completed"},
        headers=headers,
    ).json()
    assert goal["status"] == "completed"

    task = client.post(
        "/api/tasks",
        json={"title": "Deep Work Task", "category_id": "cat_work", "estimated_minutes": 60},
        headers=headers,
    ).json()
    client.post(f"/api/tasks/{task['id']}/time-logs", json={"duration_minutes": 75}, headers=headers)
    client.patch(f"/api/tasks/{task['id']}", json={"status": "completed"}, headers=headers)

    ov = client.get("/api/reports/overview", params={"period": "weekly"}).json()
    assert ov["current"]["completed_tasks_count"] == 1
    assert ov["current"]["total_minutes_logged"] == 75
    assert ov["current"]["estimated_vs_actual"]["variance_minutes"] == 15
    assert ov["goals_summary"]["completed_count"] == 1

    # Toggle daily periodic report off
    client.put("/api/settings", json={"reports": {"daily_enabled": False}}, headers=headers)
    disabled_rep = client.get("/api/reports/periodic", params={"report_type": "daily"}).json()
    assert disabled_rep["enabled"] is False

    # 9-Step Weekly Review wizard
    rev = client.post("/api/weekly-reviews/start", headers=headers)
    assert rev.status_code == 201
    rev_id = rev.json()["id"]
    assert rev.json()["completed_tasks_count"] == 1
    assert rev.json()["steps_data"]["step_6_next_week_capacity"]["free_hours"] > 0

    client.patch(
        f"/api/weekly-reviews/{rev_id}",
        json={"current_step": 8, "adjustments_note": "Focus on deep work mornings"},
        headers=headers,
    )
    confirmed = client.post(
        f"/api/weekly-reviews/{rev_id}/confirm",
        json={"summary_notes": "Solid week"},
        headers=headers,
    ).json()
    assert confirmed["is_confirmed"] is True

    ach = client.get("/api/achievements").json()
    unlocked_codes = {a["code"] for a in ach["unlocked"]}
    assert {"goal_completed", "deep_focus_60", "weekly_review_done"}.issubset(unlocked_codes)
    assert ach["points"] >= 210
    assert ach["level"] >= 3


def test_backup_verify_corruption_detection_retention_and_restore(
    client: TestClient,
    isolated_settings: Settings,
    tmp_path: Path,
) -> None:
    headers = _auth_headers(client)

    # Create task and note with managed attachment
    task = client.post("/api/tasks", json={"title": "Preserve Before Backup"}, headers=headers).json()
    note = client.post("/api/notes", json={"title": "Backup Note"}, headers=headers).json()
    up = client.post(
        "/api/attachments/upload",
        data={"entity_type": "note", "entity_id": note["id"]},
        files={"file": ("important.txt", b"Backup attachment payload", "text/plain")},
        headers=headers,
    ).json()
    att_path = Path(up["file_path"])
    assert att_path.exists()

    # Cloud backup without explicit consent must be rejected
    no_consent = client.post(
        "/api/backup/create",
        json={"destination_type": "cloud", "destination_dir": str(tmp_path / "cloud"), "cloud_consent": False},
        headers=headers,
    )
    assert no_consent.status_code == 422
    assert no_consent.json()["error"]["code"] == "cloud_consent_required"

    # Create verified local backup
    bk_res = client.post(
        "/api/backup/create",
        json={"destination_type": "local", "include_attachments": True},
        headers=headers,
    )
    assert bk_res.status_code == 201
    backup_id = bk_res.json()["id"]
    archive_path = Path(bk_res.json()["file_path"])
    assert archive_path.exists()

    ver = client.post("/api/backup/verify", json={"backup_id": backup_id}, headers=headers).json()
    assert ver["valid"] is True
    assert ver["attachments_verified"] == 1

    # Tampered archive fails verification
    bad_zip = tmp_path / "tampered.zip"
    with zipfile.ZipFile(archive_path, "r") as zin, zipfile.ZipFile(bad_zip, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.startswith("attachments/"):
                data = b"CORRUPTED"
            zout.writestr(item, data)
    bad_ver = client.post("/api/backup/verify", json={"archive_path": str(bad_zip)}, headers=headers)
    assert bad_ver.status_code == 422
    assert bad_ver.json()["error"]["code"] == "backup_corrupted"

    # Delete task and attachment file, then restore backup -> both must come back!
    client.delete(f"/api/tasks/{task['id']}", headers=headers)
    client.delete(f"/api/attachments/{up['id']}", headers=headers)
    assert not att_path.exists()
    assert client.get(f"/api/tasks/{task['id']}").status_code == 404

    restore_res = client.post("/api/backup/restore", json={"backup_id": backup_id}, headers=headers)
    assert restore_res.status_code == 200
    assert restore_res.json()["status"] == "restored"

    assert client.get(f"/api/tasks/{task['id']}").status_code == 200
    assert att_path.exists()
    assert att_path.read_bytes() == b"Backup attachment payload"

    # Verify pre-restore safety snapshot was created
    pre_restore = list(isolated_settings.pre_migration_backups_dir.glob("lifeos_pre_restore_*.db"))
    assert len(pre_restore) == 1
