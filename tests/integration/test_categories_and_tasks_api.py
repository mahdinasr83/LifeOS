"""Integration tests for categories, tags, tasks, subtasks, dependencies, reminders, recurrence, and timers."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient

from backend.core.database import utc_now
from backend.core.timezone import format_utc_iso


def _auth_headers(client: TestClient) -> dict[str, str]:
    res = client.post(
        "/api/auth/setup",
        json={"username": "admin", "password": "LifeOS#Password1", "display_name": "Admin"},
    )
    assert res.status_code == 201
    return {"X-CSRF-Token": res.json()["csrf_token"]}


def test_categories_crud_and_safe_task_unlinking(client: TestClient) -> None:
    assert client.get("/api/categories").status_code == 401
    headers = _auth_headers(client)

    defaults = client.get("/api/categories").json()
    assert len(defaults) == 4

    created = client.post(
        "/api/categories",
        json={
            "name": "سلامت و ورزش",
            "name_en": "Health & Fitness",
            "color": "#10b981",
            "description": "برنامه ورزشی و سلامت",
        },
        headers=headers,
    )
    assert created.status_code == 201
    cat_id = created.json()["id"]

    updated = client.patch(
        f"/api/categories/{cat_id}",
        json={"color": "#14b8a6", "name_en": "Fitness"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["color"] == "#14b8a6"

    # Link a task to this category, then delete the category -> task remains with category_id=None
    task = client.post(
        "/api/tasks",
        json={"title": "Morning Run", "category_id": cat_id},
        headers=headers,
    ).json()
    assert client.delete(f"/api/categories/{cat_id}", headers=headers).status_code == 200
    fetched = client.get(f"/api/tasks/{task['id']}").json()
    assert fetched["category_id"] is None


def test_task_crud_filters_overdue_and_subtasks(client: TestClient) -> None:
    headers = _auth_headers(client)
    past_due = format_utc_iso(utc_now() - timedelta(hours=3))
    future_due = format_utc_iso(utc_now() + timedelta(days=2))

    t1 = client.post(
        "/api/tasks",
        json={
            "title": "Finish quarterly report",
            "description": "Include metrics",
            "category_id": "cat_work",
            "priority": "urgent",
            "deadline_utc": past_due,
            "estimated_minutes": 90,
            "tag_names": ["finance", "Q4"],
            "subtasks": ["Collect numbers", "Review charts"],
        },
        headers=headers,
    )
    assert t1.status_code == 201
    task1 = t1.json()
    assert task1["status"] == "pending"
    assert task1["is_overdue"] is True
    assert task1["subtask_summary"] == {"total": 2, "completed": 0}
    assert {tg["name"] for tg in task1["tags"]} == {"finance", "Q4"}

    t2 = client.post(
        "/api/tasks",
        json={
            "title": "Read architecture paper",
            "category_id": "cat_study",
            "priority": "low",
            "deadline_utc": future_due,
            "tag_names": ["study"],
        },
        headers=headers,
    )
    assert t2.status_code == 201
    assert t2.json()["is_overdue"] is False

    # Virtual overdue filter + search + tag filter
    overdue_list = client.get("/api/tasks", params={"status": "overdue"}).json()
    assert [t["id"] for t in overdue_list] == [task1["id"]]

    tag_filtered = client.get("/api/tasks", params={"tag": "q4"}).json()
    assert [t["id"] for t in tag_filtered] == [task1["id"]]

    search_filtered = client.get("/api/tasks", params={"search": "architecture"}).json()
    assert len(search_filtered) == 1

    # Toggle a subtask
    sub_id = task1["subtasks"][0]["id"]
    sub_patch = client.patch(
        f"/api/tasks/{task1['id']}/subtasks/{sub_id}",
        json={"is_completed": True},
        headers=headers,
    )
    assert sub_patch.status_code == 200
    assert sub_patch.json()["is_completed"] is True

    refreshed = client.get(f"/api/tasks/{task1['id']}").json()
    assert refreshed["subtask_summary"] == {"total": 2, "completed": 1}


def test_task_dependencies_cycle_detection_and_blocking(client: TestClient) -> None:
    headers = _auth_headers(client)
    a = client.post("/api/tasks", json={"title": "Step A"}, headers=headers).json()
    b = client.post("/api/tasks", json={"title": "Step B"}, headers=headers).json()
    c = client.post("/api/tasks", json={"title": "Step C"}, headers=headers).json()

    # B depends on A; C depends on B
    assert client.post(f"/api/tasks/{b['id']}/dependencies", json={"depends_on_task_id": a["id"]}, headers=headers).status_code == 201
    assert client.post(f"/api/tasks/{c['id']}/dependencies", json={"depends_on_task_id": b["id"]}, headers=headers).status_code == 201

    # A depends on C creates cycle -> 409 dependency_cycle
    cycle = client.post(f"/api/tasks/{a['id']}/dependencies", json={"depends_on_task_id": c["id"]}, headers=headers)
    assert cycle.status_code == 409
    assert cycle.json()["error"]["code"] == "dependency_cycle"

    # Self-dependency -> 422
    assert client.post(f"/api/tasks/{a['id']}/dependencies", json={"depends_on_task_id": a["id"]}, headers=headers).status_code == 422

    # B cannot be scheduled or completed before A completes
    start_iso = format_utc_iso(utc_now() + timedelta(hours=1))
    end_iso = format_utc_iso(utc_now() + timedelta(hours=2))
    blocked_sched = client.patch(
        f"/api/tasks/{b['id']}",
        json={"planned_start_utc": start_iso, "planned_end_utc": end_iso},
        headers=headers,
    )
    assert blocked_sched.status_code == 409
    assert blocked_sched.json()["error"]["code"] == "dependency_not_completed"

    blocked_complete = client.patch(f"/api/tasks/{b['id']}", json={"status": "completed"}, headers=headers)
    assert blocked_complete.status_code == 409

    # Complete A -> B unblocks cleanly
    assert client.patch(f"/api/tasks/{a['id']}", json={"status": "completed"}, headers=headers).status_code == 200
    assert client.patch(
        f"/api/tasks/{b['id']}",
        json={"planned_start_utc": start_iso, "planned_end_utc": end_iso, "status": "completed"},
        headers=headers,
    ).status_code == 200


def test_reminders_recurrence_timer_and_history(client: TestClient) -> None:
    headers = _auth_headers(client)
    due1 = "2026-12-30T10:00:00Z"
    due2 = "2027-01-01T12:00:00Z"

    task = client.post(
        "/api/tasks",
        json={
            "title": "Daily Review",
            "deadline_utc": due1,
            "reminders": [
                {"offset_minutes": -60, "channel": "both"},
                {"offset_minutes": 0, "channel": "windows"},
            ],
            "recurrence": {"frequency": "daily", "interval_value": 1, "max_occurrences": 2},
        },
        headers=headers,
    ).json()

    assert len(task["reminders"]) == 2
    assert task["reminders"][0]["remind_at_utc"] == "2026-12-30T09:00:00Z"

    # Updating deadline shifts unsent relative reminders automatically
    client.patch(f"/api/tasks/{task['id']}", json={"deadline_utc": due2}, headers=headers)
    rems = client.get(f"/api/tasks/{task['id']}/reminders").json()
    assert rems[0]["remind_at_utc"] == "2027-01-01T11:00:00Z"

    # Start & stop timer, then log manual time
    start_res = client.post(f"/api/tasks/{task['id']}/timer/start", headers=headers)
    assert start_res.status_code == 201
    assert client.post(f"/api/tasks/{task['id']}/timer/start", headers=headers).status_code == 409
    assert client.post(f"/api/tasks/{task['id']}/timer/stop", json={"note": "Focused"}, headers=headers).status_code == 200
    assert client.post(f"/api/tasks/{task['id']}/time-logs", json={"duration_minutes": 35, "note": "Manual"}, headers=headers).status_code == 201

    after_time = client.get(f"/api/tasks/{task['id']}").json()
    assert after_time["actual_minutes"] == 35

    # Complete occurrence #1 -> logs occurrence, advances deadline +1 day, reopens task
    comp1 = client.patch(f"/api/tasks/{task['id']}", json={"status": "completed"}, headers=headers).json()
    assert comp1["status"] == "pending"
    assert comp1["deadline_utc"] == "2027-01-02T12:00:00Z"
    assert comp1["recurrence_rule"]["occurrences_created"] == 1

    # Skip occurrence #2 (final occurrence up to max_occurrences=2) -> deactivates rule
    skipped = client.post(f"/api/tasks/{task['id']}/recurrence/skip", headers=headers).json()
    assert skipped["recurrence_rule"]["is_active"] is False

    occurrences = client.get(f"/api/tasks/{task['id']}/recurrence/occurrences").json()
    assert [o["status"] for o in occurrences] == ["skipped", "completed"]

    history = client.get(f"/api/tasks/{task['id']}/history").json()
    field_names = {h["field_name"] for h in history}
    assert "created" in field_names
    assert "deadline_utc" in field_names
    assert "recurrence_advanced" in field_names
