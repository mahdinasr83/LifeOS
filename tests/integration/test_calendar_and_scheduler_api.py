"""Integration tests for /api/calendar, /api/time-blocks, /api/availability, and scheduling flow."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient

from backend.core.database import utc_now
from backend.core.timezone import format_utc_iso


def _setup_headers(client: TestClient) -> dict[str, str]:
    res = client.post(
        "/api/auth/setup",
        json={"username": "admin", "password": "LifeOS#Password1"},
    )
    assert res.status_code == 201
    return {"X-CSRF-Token": res.json()["csrf_token"]}


def test_calendar_views_saturday_start_jalali_month_and_deadlines(client: TestClient) -> None:
    headers = _setup_headers(client)

    # Create a task with a deadline on Monday 2026-12-28T12:00:00Z (no time block)
    client.post(
        "/api/tasks",
        json={"title": "Submit report", "deadline_utc": "2026-12-28T12:00:00Z", "category_id": "cat_work"},
        headers=headers,
    )

    # Default week view anchored on Monday 2026-12-28 starts on Saturday 2026-12-26 and ends Friday 2027-01-01
    week_view = client.get(
        "/api/calendar/view",
        params={"view": "week", "anchor_date": "2026-12-28"},
    )
    assert week_view.status_code == 200
    body = week_view.json()
    assert body["range_start_local"] == "2026-12-26"
    assert body["range_end_local"] == "2027-01-01"
    assert len(body["days"]) == 7
    assert body["days"][0]["dual_date"]["weekday"]["key"] == "saturday"
    assert len(body["deadlines"]) == 1
    assert len(body["unscheduled_tasks"]) == 1

    # Jalali month view for 1405/10 (Dey 1405 = 30 days: 2026-12-22 .. 2027-01-20)
    month_view = client.get(
        "/api/calendar/view",
        params={"view": "month", "anchor_date": "2026-12-28", "calendar_mode": "jalali"},
    ).json()
    assert len(month_view["days"]) == 30
    assert month_view["days"][0]["dual_date"]["jalali"]["slash"] == "1405/10/01"
    assert month_view["days"][-1]["dual_date"]["jalali"]["slash"] == "1405/10/30"


def test_time_blocking_conflicts_availability_exceptions_and_resize(client: TestClient) -> None:
    headers = _setup_headers(client)

    study_task = client.post(
        "/api/tasks",
        json={"title": "Thesis Chapter", "category_id": "cat_study", "estimated_minutes": 60},
        headers=headers,
    ).json()
    work_task = client.post(
        "/api/tasks",
        json={"title": "Code Review", "category_id": "cat_work", "estimated_minutes": 60},
        headers=headers,
    ).json()

    # Monday 2026-12-28 09:00-10:00 Tehran == 05:30-06:30 UTC (inside default cat_work reserved window)
    start_iso = "2026-12-28T05:30:00Z"
    end_iso = "2026-12-28T06:30:00Z"

    # Study task inside work reserved window must fail with schedule_conflict
    conflict_res = client.post(
        "/api/time-blocks",
        json={"task_id": study_task["id"], "start_at_utc": start_iso, "end_at_utc": end_iso},
        headers=headers,
    )
    assert conflict_res.status_code == 409
    assert conflict_res.json()["error"]["code"] == "schedule_conflict"

    # Work task inside work reserved window succeeds and syncs task planned window
    ok_res = client.post(
        "/api/time-blocks",
        json={"task_id": work_task["id"], "start_at_utc": start_iso, "end_at_utc": end_iso},
        headers=headers,
    )
    assert ok_res.status_code == 201
    block_id = ok_res.json()["id"]
    fetched_task = client.get(f"/api/tasks/{work_task['id']}").json()
    assert fetched_task["planned_start_utc"] == start_iso
    assert fetched_task["planned_end_utc"] == end_iso

    # Resize work block to 90 minutes (06:30 -> 07:00 UTC)
    resized = client.patch(
        f"/api/time-blocks/{block_id}",
        json={"end_at_utc": "2026-12-28T07:00:00Z"},
        headers=headers,
    )
    assert resized.status_code == 200
    assert client.get(f"/api/tasks/{work_task['id']}").json()["planned_end_utc"] == "2026-12-28T07:00:00Z"

    # Add temporary exception on Tuesday 2026-12-29 making work hours flexible (leave day)
    exc = client.post(
        "/api/availability/exceptions",
        json={
            "title": "Personal Leave",
            "exception_date_local": "2026-12-29",
            "start_time_local": "08:15",
            "end_time_local": "17:15",
            "availability_type": "flexible",
        },
        headers=headers,
    )
    assert exc.status_code == 201

    # Now study task CAN be scheduled at 09:00-10:00 Tehran (05:30-06:30 UTC) on Tuesday 2026-12-29
    study_ok = client.post(
        "/api/time-blocks",
        json={
            "task_id": study_task["id"],
            "start_at_utc": "2026-12-29T05:30:00Z",
            "end_at_utc": "2026-12-29T06:30:00Z",
        },
        headers=headers,
    )
    assert study_ok.status_code == 201


def test_deterministic_scheduler_missed_reschedule_and_confirmation_gate(client: TestClient) -> None:
    headers = _setup_headers(client)

    # 1. Task planned in the past (missed)
    past_start = format_utc_iso(utc_now() - timedelta(hours=5))
    past_end = format_utc_iso(utc_now() - timedelta(hours=4))
    missed_task = client.post(
        "/api/tasks",
        json={
            "title": "Missed Work Task",
            "category_id": "cat_work",
            "priority": "urgent",
            "estimated_minutes": 30,
            "planned_start_utc": past_start,
            "planned_end_utc": past_end,
        },
        headers=headers,
    ).json()

    # 2. Unscheduled eligible task + unscheduled blocked task
    prereq = client.post(
        "/api/tasks",
        json={"title": "Prereq", "category_id": "cat_work", "estimated_minutes": 30},
        headers=headers,
    ).json()
    blocked = client.post(
        "/api/tasks",
        json={"title": "Dependent", "category_id": "cat_work", "estimated_minutes": 30},
        headers=headers,
    ).json()
    client.post(
        f"/api/tasks/{blocked['id']}/dependencies",
        json={"depends_on_task_id": prereq["id"]},
        headers=headers,
    )

    # Suggest schedule does NOT mutate DB
    suggest_res = client.post(
        "/api/calendar/schedule/suggest",
        json={"horizon_days": 7, "daily_energy": "medium"},
        headers=headers,
    )
    assert suggest_res.status_code == 200
    s_body = suggest_res.json()
    assert s_body["requires_confirmation"] is True
    assert [p["task_id"] for p in s_body["proposals"]] == [prereq["id"]]
    assert [s["task_id"] for s in s_body["skipped"]] == [blocked["id"]]
    assert client.get("/api/time-blocks").json() == []

    # Reschedule missed detects missed_task & proposes future slot without mutating DB
    missed_res = client.post(
        "/api/calendar/schedule/reschedule-missed",
        json={"horizon_days": 7},
        headers=headers,
    )
    assert missed_res.status_code == 200
    m_body = missed_res.json()
    assert m_body["missed_count"] == 1
    assert m_body["proposals"][0]["task_id"] == missed_task["id"]
    assert client.get(f"/api/tasks/{missed_task['id']}").json()["planned_start_utc"] == past_start

    # User approves and applies proposal
    chosen = m_body["proposals"][0]
    apply_res = client.post(
        "/api/calendar/schedule/apply",
        json={
            "source": "scheduler",
            "proposals": [
                {
                    "task_id": chosen["task_id"],
                    "start_at_utc": chosen["proposed_start_utc"],
                    "end_at_utc": chosen["proposed_end_utc"],
                    "title": chosen["task_title"],
                    "category_id": chosen["category_id"],
                }
            ],
        },
        headers=headers,
    )
    assert apply_res.status_code == 200
    assert apply_res.json()["applied_count"] == 1

    updated_missed = client.get(f"/api/tasks/{missed_task['id']}").json()
    assert updated_missed["planned_start_utc"] == chosen["proposed_start_utc"]
    history = client.get(f"/api/tasks/{missed_task['id']}/history").json()
    assert any(h["change_source"] == "scheduler" for h in history)
