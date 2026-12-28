"""SQLite persistence and hydration helpers for tasks and related entities."""

from __future__ import annotations

from collections import deque
from typing import Any

from backend.core.database import new_id, utc_now, utc_now_iso
from backend.core.exceptions import NotFoundError
from backend.core.timezone import parse_utc_iso
from backend.modules.tags.router import TagService
from backend.modules.tasks.recurrence import parse_rule_json_fields


def record_task_history(
    conn,
    *,
    task_id: str,
    field_name: str,
    old_value: Any,
    new_value: Any,
    change_source: str = "user",
) -> None:
    """Persist an audit entry for important task changes."""
    old_str = None if old_value is None else str(old_value)
    new_str = None if new_value is None else str(new_value)
    if old_str == new_str and field_name != "created":
        return
    conn.execute(
        """
        INSERT INTO task_history (id, task_id, field_name, old_value, new_value, change_source, changed_at)
        VALUES (?, ?, ?, ?, ?, ?, ?);
        """,
        (new_id(), task_id, field_name, old_str, new_str, change_source, utc_now_iso()),
    )


def ensure_foreign_refs_exist(
    conn,
    *,
    category_id: str | None = None,
    goal_id: str | None = None,
    project_id: str | None = None,
    parent_task_id: str | None = None,
) -> None:
    """Validate optional foreign references cleanly before SQLite insert/update."""
    checks = (
        (category_id, "categories", "category_not_found", "Category"),
        (goal_id, "goals", "goal_not_found", "Goal"),
        (project_id, "projects", "project_not_found", "Project"),
        (parent_task_id, "tasks", "parent_task_not_found", "Parent task"),
    )
    for ref_id, table, code, label in checks:
        if ref_id is None:
            continue
        found = conn.execute(f"SELECT id FROM {table} WHERE id = ?;", (ref_id,)).fetchone()
        if found is None:
            raise NotFoundError(f"{label} '{ref_id}' not found.", code=code)


def has_parent_cycle(conn, task_id: str, candidate_parent_id: str | None) -> bool:
    """Detect whether assigning candidate_parent_id creates a parent-child loop."""
    cur = candidate_parent_id
    visited: set[str] = {task_id}
    while cur is not None:
        if cur in visited:
            return True
        visited.add(cur)
        row = conn.execute("SELECT parent_task_id FROM tasks WHERE id = ?;", (cur,)).fetchone()
        cur = row["parent_task_id"] if row else None
    return False


def has_dependency_cycle(conn, task_id: str, depends_on_task_id: str) -> bool:
    """Detect cycle if adding edge (task_id depends on depends_on_task_id)."""
    if task_id == depends_on_task_id:
        return True
    # Check whether task_id is already reachable upstream from depends_on_task_id
    queue: deque[str] = deque([depends_on_task_id])
    visited: set[str] = set()
    while queue:
        current = queue.popleft()
        if current == task_id:
            return True
        if current in visited:
            continue
        visited.add(current)
        rows = conn.execute(
            "SELECT depends_on_task_id FROM task_dependencies WHERE task_id = ?;",
            (current,),
        ).fetchall()
        for r in rows:
            queue.append(r["depends_on_task_id"])
    return False


def sync_task_tags(conn, task_id: str, tag_names: list[str]) -> None:
    """Replace tag links for a task using normalized deduplicated tag names."""
    tag_service = TagService(db=None)  # type: ignore[arg-type]
    conn.execute("DELETE FROM task_tags WHERE task_id = ?;", (task_id,))
    seen: set[str] = set()
    for raw_name in tag_names:
        cleaned = raw_name.strip()
        if not cleaned:
            continue
        lowered = cleaned.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        tag = tag_service.get_or_create_tag(conn, cleaned)
        conn.execute(
            "INSERT OR IGNORE INTO task_tags (task_id, tag_id) VALUES (?, ?);",
            (task_id, tag["id"]),
        )


def _format_subtask(row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "task_id": row["task_id"],
        "title": row["title"],
        "is_completed": bool(row["is_completed"]),
        "sort_order": row["sort_order"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "completed_at": row["completed_at"],
    }


def _format_reminder(row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "entity_type": row["entity_type"],
        "entity_id": row["entity_id"],
        "task_id": row["task_id"],
        "remind_at_utc": row["remind_at_utc"],
        "offset_minutes": row["offset_minutes"],
        "channel": row["channel"],
        "sound_enabled": bool(row["sound_enabled"]),
        "is_sent": bool(row["is_sent"]),
        "sent_at_utc": row["sent_at_utc"],
        "is_dismissed": bool(row["is_dismissed"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _format_time_log(row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "task_id": row["task_id"],
        "started_at_utc": row["started_at_utc"],
        "ended_at_utc": row["ended_at_utc"],
        "duration_seconds": row["duration_seconds"],
        "is_manual": bool(row["is_manual"]),
        "note": row["note"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def hydrate_tasks(conn, task_rows: list) -> list[dict[str, Any]]:
    """Batch-load related entities for a list of task rows without N+1 query explosions."""
    if not task_rows:
        return []

    task_ids = [r["id"] for r in task_rows]
    placeholders = ",".join("?" for _ in task_ids)

    # Categories lookup
    cat_map = {
        r["id"]: dict(r)
        for r in conn.execute("SELECT id, name, color FROM categories;").fetchall()
    }

    # Tags
    tags_by_task: dict[str, list[dict[str, str]]] = {tid: [] for tid in task_ids}
    for r in conn.execute(
        f"""
        SELECT tt.task_id, tg.id, tg.name, tg.color
        FROM task_tags tt
        JOIN tags tg ON tg.id = tt.tag_id
        WHERE tt.task_id IN ({placeholders})
        ORDER BY tg.name ASC;
        """,
        task_ids,
    ).fetchall():
        tags_by_task[r["task_id"]].append({"id": r["id"], "name": r["name"], "color": r["color"]})

    # Subtasks
    subtasks_by_task: dict[str, list[dict[str, Any]]] = {tid: [] for tid in task_ids}
    for r in conn.execute(
        f"SELECT * FROM subtasks WHERE task_id IN ({placeholders}) ORDER BY sort_order ASC, created_at ASC;",
        task_ids,
    ).fetchall():
        subtasks_by_task[r["task_id"]].append(_format_subtask(r))

    # Dependencies (blocked_by & blocking)
    blocked_by_map: dict[str, list[dict[str, Any]]] = {tid: [] for tid in task_ids}
    blocking_map: dict[str, list[dict[str, Any]]] = {tid: [] for tid in task_ids}
    for r in conn.execute(
        f"""
        SELECT td.*, req.title AS req_title, req.status AS req_status
        FROM task_dependencies td
        JOIN tasks req ON req.id = td.depends_on_task_id
        WHERE td.task_id IN ({placeholders})
        ORDER BY td.created_at ASC;
        """,
        task_ids,
    ).fetchall():
        blocked_by_map[r["task_id"]].append(
            {
                "id": r["id"],
                "task_id": r["task_id"],
                "depends_on_task_id": r["depends_on_task_id"],
                "dependency_type": r["dependency_type"],
                "title": r["req_title"],
                "status": r["req_status"],
                "created_at": r["created_at"],
            }
        )
    for r in conn.execute(
        f"""
        SELECT td.*, dep.title AS dep_title, dep.status AS dep_status
        FROM task_dependencies td
        JOIN tasks dep ON dep.id = td.task_id
        WHERE td.depends_on_task_id IN ({placeholders})
        ORDER BY td.created_at ASC;
        """,
        task_ids,
    ).fetchall():
        blocking_map[r["depends_on_task_id"]].append(
            {
                "id": r["id"],
                "task_id": r["task_id"],
                "depends_on_task_id": r["depends_on_task_id"],
                "dependency_type": r["dependency_type"],
                "title": r["dep_title"],
                "status": r["dep_status"],
                "created_at": r["created_at"],
            }
        )

    # Reminders
    reminders_by_task: dict[str, list[dict[str, Any]]] = {tid: [] for tid in task_ids}
    for r in conn.execute(
        f"SELECT * FROM reminders WHERE task_id IN ({placeholders}) ORDER BY remind_at_utc ASC;",
        task_ids,
    ).fetchall():
        reminders_by_task[r["task_id"]].append(_format_reminder(r))

    # Recurrence rules
    recurrence_by_task: dict[str, dict[str, Any]] = {}
    for r in conn.execute(
        f"SELECT * FROM recurrence_rules WHERE task_id IN ({placeholders});",
        task_ids,
    ).fetchall():
        recurrence_by_task[r["task_id"]] = parse_rule_json_fields(r)

    # Active timers
    active_timer_by_task: dict[str, dict[str, Any]] = {}
    for r in conn.execute(
        f"SELECT * FROM task_time_logs WHERE task_id IN ({placeholders}) AND ended_at_utc IS NULL;",
        task_ids,
    ).fetchall():
        active_timer_by_task[r["task_id"]] = _format_time_log(r)

    now = utc_now()
    results: list[dict[str, Any]] = []
    for row in task_rows:
        tid = row["id"]
        cat = cat_map.get(row["category_id"]) if row["category_id"] else None
        subs = subtasks_by_task[tid]
        completed_subs = sum(1 for s in subs if s["is_completed"])
        prereqs = blocked_by_map[tid]
        is_blocked = any(p["status"] != "completed" for p in prereqs)
        deadline = row["deadline_utc"]
        is_overdue = bool(
            deadline is not None
            and row["status"] != "completed"
            and parse_utc_iso(deadline) < now
        )
        results.append(
            {
                "id": tid,
                "title": row["title"],
                "description": row["description"],
                "category_id": row["category_id"],
                "category_name": cat["name"] if cat else None,
                "category_color": cat["color"] if cat else None,
                "status": row["status"],
                "is_overdue": is_overdue,
                "is_blocked": is_blocked,
                "priority": row["priority"],
                "planned_start_utc": row["planned_start_utc"],
                "planned_end_utc": row["planned_end_utc"],
                "deadline_utc": deadline,
                "estimated_minutes": row["estimated_minutes"],
                "actual_minutes": row["actual_minutes"],
                "goal_id": row["goal_id"],
                "project_id": row["project_id"],
                "parent_task_id": row["parent_task_id"],
                "energy_level": row["energy_level"],
                "is_archived": bool(row["is_archived"]),
                "sort_order": row["sort_order"],
                "tags": tags_by_task[tid],
                "subtasks": subs,
                "subtask_summary": {"total": len(subs), "completed": completed_subs},
                "blocked_by": prereqs,
                "blocking": blocking_map[tid],
                "reminders": reminders_by_task[tid],
                "recurrence_rule": recurrence_by_task.get(tid),
                "active_timer": active_timer_by_task.get(tid),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "completed_at": row["completed_at"],
            }
        )
    return results
