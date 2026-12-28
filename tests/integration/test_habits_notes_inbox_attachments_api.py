"""Integration tests for Habits, Notes, Attachments (managed & linked), and Inbox conversion."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from backend.core.jalali import date_to_jalali
from backend.core.timezone import DEFAULT_TIMEZONE, now_in_timezone


def _auth_headers(client: TestClient) -> dict[str, str]:
    res = client.post(
        "/api/auth/setup",
        json={"username": "admin", "password": "LifeOS#Password1"},
    )
    assert res.status_code == 201
    return {"X-CSRF-Token": res.json()["csrf_token"]}


def test_habits_simple_quantified_streaks_and_jalali_monthly_report(client: TestClient) -> None:
    headers = _auth_headers(client)
    today = now_in_timezone(DEFAULT_TIMEZONE).date()
    yesterday = today - timedelta(days=1)
    two_days_ago = today - timedelta(days=2)

    simple = client.post(
        "/api/habits",
        json={"title": "Morning Walk", "habit_type": "simple", "category_id": "cat_personal"},
        headers=headers,
    ).json()
    quant = client.post(
        "/api/habits",
        json={"title": "Deep Reading", "habit_type": "quantified", "unit": "minutes", "target_value": 30},
        headers=headers,
    ).json()

    # Log 3-day streak on simple habit
    for d in (two_days_ago, yesterday, today):
        res = client.post(
            "/api/habit-logs",
            json={"habit_id": simple["id"], "log_date_local": d.isoformat(), "completed": True},
            headers=headers,
        )
        assert res.status_code == 201

    # Log below-target (15 < 30 -> False) yesterday and >= target (40 >= 30 -> True) today on quantified habit
    q_yest = client.post(
        "/api/habit-logs",
        json={"habit_id": quant["id"], "log_date_local": yesterday.isoformat(), "value": 15},
        headers=headers,
    ).json()
    assert q_yest["completed"] is False
    q_today = client.post(
        "/api/habit-logs",
        json={"habit_id": quant["id"], "log_date_local": today.isoformat(), "value": 40},
        headers=headers,
    ).json()
    assert q_today["completed"] is True

    simple_fetched = client.get(f"/api/habits/{simple['id']}").json()
    assert simple_fetched["metrics"]["current_streak"] == 3
    assert simple_fetched["metrics"]["longest_streak"] == 3
    assert len(simple_fetched["metrics"]["calendar_30d"]) == 30

    # Jalali monthly report
    j_today = date_to_jalali(today)
    report = client.get(
        f"/api/habits/{quant['id']}/report",
        params={"jalali_year": j_today.year, "jalali_month": j_today.month},
    ).json()
    assert report["total_value"] >= 40.0
    assert report["completed_days"] >= 1

    # Verify habits stay strictly separate from tasks
    assert client.get("/api/tasks").json() == []


def test_notes_linking_and_managed_vs_linked_attachments(
    client: TestClient,
    tmp_path: Path,
) -> None:
    headers = _auth_headers(client)

    task = client.post("/api/tasks", json={"title": "Research Note Target"}, headers=headers).json()
    goal = client.post("/api/goals", json={"title": "Goal Target", "horizon": "short_term"}, headers=headers).json()
    proj = client.post("/api/projects", json={"name": "Project Target", "mode": "simple"}, headers=headers).json()
    ev = client.post(
        "/api/calendar/events",
        json={"title": "Event Target", "start_at_utc": "2026-12-28T10:00:00Z", "end_at_utc": "2026-12-28T11:00:00Z"},
        headers=headers,
    ).json()

    note = client.post(
        "/api/notes",
        json={
            "title": "Architecture Summary",
            "content": "Local-first design details.",
            "tags": ["design", "lifeos"],
            "linked_task_id": task["id"],
            "linked_project_id": proj["id"],
            "linked_goal_id": goal["id"],
            "linked_event_id": ev["id"],
            "is_pinned": True,
        },
        headers=headers,
    )
    assert note.status_code == 201
    note_id = note.json()["id"]
    assert note.json()["linked_task_title"] == "Research Note Target"
    assert note.json()["linked_project_name"] == "Project Target"

    # Search & filter
    assert len(client.get("/api/notes", params={"tag": "lifeos", "pinned_only": True}).json()) == 1
    assert len(client.get("/api/notes", params={"linked_event_id": ev["id"]}).json()) == 1

    # Managed upload + preview + file serve + delete
    up = client.post(
        "/api/attachments/upload",
        data={"entity_type": "note", "entity_id": note_id},
        files={"file": ("readme.txt", b"Hello LifeOS attachment!", "text/plain")},
        headers=headers,
    )
    assert up.status_code == 201
    managed_att = up.json()
    managed_path = Path(managed_att["file_path"])
    assert managed_path.exists()

    prev = client.get(f"/api/attachments/{managed_att['id']}/preview").json()
    assert prev["preview_kind"] == "text"
    assert "Hello LifeOS attachment!" in prev["text_content"]

    raw_res = client.get(f"/api/attachments/{managed_att['id']}/file")
    assert raw_res.status_code == 200
    assert raw_res.content == b"Hello LifeOS attachment!"

    del_managed = client.delete(f"/api/attachments/{managed_att['id']}", headers=headers).json()
    assert del_managed["deleted_managed_copy"] is True
    assert not managed_path.exists()

    # External local file link -> delete link MUST NOT delete original file on disk!
    external_file = tmp_path / "important_user_doc.md"
    external_file.write_text("# Do not delete me", encoding="utf-8")

    linked = client.post(
        "/api/attachments/link",
        json={"entity_type": "note", "entity_id": note_id, "local_path": str(external_file)},
        headers=headers,
    )
    assert linked.status_code == 201
    linked_id = linked.json()["id"]
    assert client.get(f"/api/attachments/{linked_id}/preview").json()["preview_kind"] == "text"

    del_linked = client.delete(f"/api/attachments/{linked_id}", headers=headers).json()
    assert del_linked["deleted_managed_copy"] is False
    assert external_file.exists() is True


def test_inbox_quick_capture_and_atomic_conversion(client: TestClient) -> None:
    headers = _auth_headers(client)

    inbox_task = client.post(
        "/api/inbox",
        json={"title": "Buy SSD for backups", "content": "1TB NVMe", "item_type": "task"},
        headers=headers,
    )
    assert inbox_task.status_code == 201
    it_id = inbox_task.json()["id"]

    converted = client.post(
        f"/api/inbox/{it_id}/convert",
        json={"target_type": "task", "category_id": "cat_personal", "priority": "high"},
        headers=headers,
    )
    assert converted.status_code == 200
    c_body = converted.json()
    assert c_body["inbox_item"]["status"] == "converted"
    assert c_body["converted_entity_type"] == "task"

    # Task exists in /api/tasks
    created_task = client.get(f"/api/tasks/{c_body['converted_entity_id']}").json()
    assert created_task["title"] == "Buy SSD for backups"
    assert created_task["priority"] == "high"

    # Cannot convert same item twice
    dup = client.post(
        f"/api/inbox/{it_id}/convert",
        json={"target_type": "note"},
        headers=headers,
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "already_converted"
