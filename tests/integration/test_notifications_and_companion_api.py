"""Integration tests for Notification Evaluator, preferences, and DPAPI-secured Companion IPC."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from backend.core.database import DatabaseManager, new_id, utc_now, utc_now_iso
from backend.core.timezone import format_utc_iso
from backend.modules.notifications.service import NotificationService


def _auth_headers(client: TestClient) -> dict[str, str]:
    res = client.post(
        "/api/auth/setup",
        json={"username": "admin", "password": "LifeOS#Password1"},
    )
    assert res.status_code == 201
    return {"X-CSRF-Token": res.json()["csrf_token"]}


def test_notification_evaluator_covers_all_seven_types_and_deduplicates(
    client: TestClient,
    db_manager: DatabaseManager,
) -> None:
    headers = _auth_headers(client)

    # Friday 2027-01-01 10:30 Asia/Tehran == 2027-01-01T07:00:00Z
    friday_now = datetime(2027, 1, 1, 7, 0, 0, tzinfo=timezone.utc)
    due_rem = format_utc_iso(friday_now - timedelta(minutes=5))
    past_deadline = format_utc_iso(friday_now - timedelta(hours=2))
    upcoming_event_start = format_utc_iso(friday_now + timedelta(minutes=10))
    upcoming_event_end = format_utc_iso(friday_now + timedelta(minutes=40))

    # 1. Task with due reminder & 4. Task overdue
    client.post(
        "/api/tasks",
        json={
            "title": "Due Reminder Task",
            "deadline_utc": past_deadline,
            "reminders": [{"remind_at_utc": due_rem}],
        },
        headers=headers,
    )

    # 2. Upcoming fixed event
    client.post(
        "/api/calendar/events",
        json={
            "title": "Sync Meeting",
            "start_at_utc": upcoming_event_start,
            "end_at_utc": upcoming_event_end,
            "is_fixed": True,
        },
        headers=headers,
    )

    # 3. Habit with reminder_time_local <= 10:30
    client.post(
        "/api/habits",
        json={"title": "Hydrate", "habit_type": "simple", "reminder_time_local": "09:00"},
        headers=headers,
    )

    # 6. Conflicting time block overlapping upcoming_event
    with db_manager.transaction() as conn:
        conn.execute(
            """
            INSERT INTO time_blocks (
                id, title, start_at_utc, end_at_utc, block_source, is_locked, created_at, updated_at
            ) VALUES (?, 'Conflicting Block', ?, ?, 'manual', 0, ?, ?);
            """,
            (new_id(), upcoming_event_start, upcoming_event_end, utc_now_iso(), utc_now_iso()),
        )

    service = NotificationService(db_manager)
    # 5. daily_summary & 7. weekly_review also trigger on Friday 10:30 Tehran
    created = service.evaluate_due_notifications(now_override=friday_now)
    types_created = {item["notification_type"] for item in created}
    assert types_created == {
        "task",
        "event",
        "habit",
        "overdue",
        "daily_summary",
        "conflict",
        "weekly_review",
    }

    # Re-running evaluation on same day must NOT duplicate any notifications
    second_run = service.evaluate_due_notifications(now_override=friday_now)
    assert second_run == []


def test_notification_preferences_read_dismiss_and_companion_auth(client: TestClient) -> None:
    headers = _auth_headers(client)

    # Companion endpoint rejects missing/wrong token
    assert client.get("/api/notifications/companion/pending").status_code == 403
    assert (
        client.get(
            "/api/notifications/companion/pending",
            headers={"X-Companion-Token": "wrong-token"},
        ).status_code
        == 403
    )

    # Create task with due reminder
    past_rem = format_utc_iso(utc_now() - timedelta(minutes=1))
    client.post(
        "/api/tasks",
        json={"title": "Bell Alert", "reminders": [{"remind_at_utc": past_rem}]},
        headers=headers,
    )

    eval_res = client.post("/api/notifications/evaluate", headers=headers)
    assert eval_res.status_code == 200
    assert eval_res.json()["created_count"] >= 1

    notifs = client.get("/api/notifications").json()
    target_id = notifs[0]["id"]
    assert client.post(f"/api/notifications/{target_id}/read", headers=headers).json()["status"] == "read"
    assert client.post(f"/api/notifications/{target_id}/dismiss", headers=headers).json()["status"] == "dismissed"

    # Update preferences
    pref_res = client.put(
        "/api/notifications/preferences",
        json={"sound_enabled": False, "event_lead_minutes": 30, "types": {"overdue": False}},
        headers=headers,
    )
    assert pref_res.status_code == 200
    assert pref_res.json()["sound_enabled"] is False
    assert pref_res.json()["types"]["overdue"] is False

    # Mark remaining notifications read
    assert client.post("/api/notifications/read-all", headers=headers).status_code == 200


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI vault test requires win32")
def test_companion_ipc_with_dpapi_token(client: TestClient) -> None:
    headers = _auth_headers(client)
    past_rem = format_utc_iso(utc_now() - timedelta(minutes=1))
    client.post(
        "/api/tasks",
        json={"title": "WinToast Test", "reminders": [{"remind_at_utc": past_rem}]},
        headers=headers,
    )

    # Companion token stored in app.state.vault
    from backend.modules.notifications.service import ensure_companion_ipc_token

    token = ensure_companion_ipc_token(client.app.state.vault)
    pending = client.get(
        "/api/notifications/companion/pending",
        headers={"X-Companion-Token": token},
    )
    assert pending.status_code == 200
    items = pending.json()["notifications"]
    assert len(items) >= 1

    ack = client.post(
        "/api/notifications/companion/ack",
        json={"notification_ids": [i["id"] for i in items], "delivered_via": "windows"},
        headers={"X-Companion-Token": token},
    )
    assert ack.status_code == 200
    assert ack.json()["acknowledged_count"] == len(items)
