"""Business logic for tasks, subtasks, dependencies, reminders, recurrence, and timers."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

from backend.core.database import DatabaseManager, new_id, utc_now, utc_now_iso
from backend.core.exceptions import ConflictError, NotFoundError, ValidationError
from backend.core.progress import (
    recalculate_goal_progress_in_tx,
    recalculate_project_progress_in_tx,
)
from backend.core.timezone import format_utc_iso, parse_utc_iso
from backend.modules.tasks.recurrence import (
    compute_next_occurrence,
    has_reached_recurrence_limit,
    parse_rule_json_fields,
)
from backend.modules.tasks.repository import (
    _format_reminder,
    _format_subtask,
    _format_time_log,
    ensure_foreign_refs_exist,
    has_dependency_cycle,
    has_parent_cycle,
    hydrate_tasks,
    record_task_history,
    sync_task_tags,
)
from backend.modules.tasks.schemas import (
    DependencyCreateRequest,
    RecurrenceRuleUpsertRequest,
    ReminderCreateRequest,
    SubtaskCreateRequest,
    SubtaskUpdateRequest,
    TaskCreateRequest,
    TaskUpdateRequest,
    TimeLogCreateRequest,
)

AUDITED_TASK_FIELDS = (
    "title",
    "status",
    "priority",
    "category_id",
    "planned_start_utc",
    "planned_end_utc",
    "deadline_utc",
    "estimated_minutes",
    "goal_id",
    "project_id",
    "energy_level",
    "is_archived",
)


def _normalize_optional_utc(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    return format_utc_iso(parse_utc_iso(value))


def _validate_planned_window(start_utc: str | None, end_utc: str | None) -> None:
    if start_utc and end_utc:
        if parse_utc_iso(end_utc) <= parse_utc_iso(start_utc):
            raise ValidationError(
                "planned_end_utc must be strictly after planned_start_utc.",
                code="invalid_time_window",
            )


class TaskService:
    """Service orchestrating all task lifecycle operations inside explicit SQLite transactions."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def _get_task_row_or_404(self, conn, task_id: str):
        row = conn.execute("SELECT * FROM tasks WHERE id = ?;", (task_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"Task '{task_id}' not found.", code="task_not_found")
        return row

    def list_tasks(
        self,
        *,
        search: str | None = None,
        status: str | None = None,
        priority: str | None = None,
        category_id: str | None = None,
        tag: str | None = None,
        goal_id: str | None = None,
        project_id: str | None = None,
        parent_task_id: str | None = None,
        include_archived: bool = False,
        unscheduled_only: bool = False,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []

        if not include_archived:
            clauses.append("t.is_archived = 0")
        if search:
            q = f"%{search.strip()}%"
            clauses.append("(t.title LIKE ? OR t.description LIKE ?)")
            params.extend([q, q])
        if status == "overdue":
            clauses.append("t.status != 'completed' AND t.deadline_utc IS NOT NULL AND t.deadline_utc < ?")
            params.append(utc_now_iso())
        elif status in ("pending", "in_progress", "completed"):
            clauses.append("t.status = ?")
            params.append(status)
        if priority:
            clauses.append("t.priority = ?")
            params.append(priority)
        if category_id:
            clauses.append("t.category_id = ?")
            params.append(category_id)
        if goal_id:
            clauses.append("t.goal_id = ?")
            params.append(goal_id)
        if project_id:
            clauses.append("t.project_id = ?")
            params.append(project_id)
        if parent_task_id:
            clauses.append("t.parent_task_id = ?")
            params.append(parent_task_id)
        if unscheduled_only:
            clauses.append("t.planned_start_utc IS NULL AND t.planned_end_utc IS NULL")
        if tag:
            clauses.append(
                """
                EXISTS (
                    SELECT 1 FROM task_tags tt
                    JOIN tags tg ON tg.id = tt.tag_id
                    WHERE tt.task_id = t.id AND LOWER(tg.name) = LOWER(?)
                )
                """
            )
            params.append(tag.strip())

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT t.*
            FROM tasks t
            {where_sql}
            ORDER BY
                CASE t.status WHEN 'in_progress' THEN 0 WHEN 'pending' THEN 1 ELSE 2 END,
                CASE t.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END,
                COALESCE(t.deadline_utc, '9999-12-31T23:59:59Z') ASC,
                t.created_at DESC;
        """
        with self.db.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
            return hydrate_tasks(conn, rows)

    def get_task(self, task_id: str) -> dict[str, Any]:
        with self.db.connection() as conn:
            row = self._get_task_row_or_404(conn, task_id)
            return hydrate_tasks(conn, [row])[0]

    def create_task(self, payload: TaskCreateRequest) -> dict[str, Any]:
        planned_start = _normalize_optional_utc(payload.planned_start_utc)
        planned_end = _normalize_optional_utc(payload.planned_end_utc)
        deadline = _normalize_optional_utc(payload.deadline_utc)
        _validate_planned_window(planned_start, planned_end)

        task_id = new_id()
        now_iso = utc_now_iso()
        completed_at = now_iso if payload.status == "completed" else None

        with self.db.transaction() as conn:
            ensure_foreign_refs_exist(
                conn,
                category_id=payload.category_id,
                goal_id=payload.goal_id,
                project_id=payload.project_id,
                parent_task_id=payload.parent_task_id,
            )
            conn.execute(
                """
                INSERT INTO tasks (
                    id, title, description, category_id, status, priority,
                    planned_start_utc, planned_end_utc, deadline_utc, estimated_minutes,
                    actual_minutes, goal_id, project_id, parent_task_id, energy_level,
                    is_archived, sort_order, created_at, updated_at, completed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, 0, 0, ?, ?, ?);
                """,
                (
                    task_id,
                    payload.title,
                    payload.description.strip(),
                    payload.category_id,
                    payload.status,
                    payload.priority,
                    planned_start,
                    planned_end,
                    deadline,
                    payload.estimated_minutes,
                    payload.goal_id,
                    payload.project_id,
                    payload.parent_task_id,
                    payload.energy_level,
                    now_iso,
                    now_iso,
                    completed_at,
                ),
            )
            record_task_history(
                conn,
                task_id=task_id,
                field_name="created",
                old_value=None,
                new_value=payload.title,
            )
            if payload.tag_names:
                sync_task_tags(conn, task_id, payload.tag_names)

            for idx, sub_title in enumerate(payload.subtasks, start=1):
                cleaned = sub_title.strip()
                if cleaned:
                    conn.execute(
                        """
                        INSERT INTO subtasks (id, task_id, title, is_completed, sort_order, created_at, updated_at)
                        VALUES (?, ?, ?, 0, ?, ?, ?);
                        """,
                        (new_id(), task_id, cleaned, idx, now_iso, now_iso),
                    )

            for rem in payload.reminders:
                self._insert_reminder_in_tx(
                    conn,
                    task_id=task_id,
                    deadline_utc=deadline,
                    planned_start_utc=planned_start,
                    payload=rem,
                    now_iso=now_iso,
                )

            if payload.recurrence is not None:
                self._upsert_recurrence_in_tx(
                    conn,
                    task_id=task_id,
                    anchor_utc=deadline or planned_start or now_iso,
                    payload=payload.recurrence,
                    now_iso=now_iso,
                )

            recalculate_goal_progress_in_tx(conn, payload.goal_id, now_iso)
            recalculate_project_progress_in_tx(conn, payload.project_id, now_iso)

            row = conn.execute("SELECT * FROM tasks WHERE id = ?;", (task_id,)).fetchone()
            return hydrate_tasks(conn, [row])[0]

    def update_task(self, task_id: str, payload: TaskUpdateRequest) -> dict[str, Any]:
        patch = payload.model_dump(exclude_unset=True)
        allow_incomplete = bool(patch.pop("allow_incomplete_dependencies", False))
        tag_names = patch.pop("tag_names", None)
        now_iso = utc_now_iso()

        with self.db.transaction() as conn:
            existing = self._get_task_row_or_404(conn, task_id)
            updated = dict(existing)

            for ts_field in ("planned_start_utc", "planned_end_utc", "deadline_utc"):
                if ts_field in patch:
                    patch[ts_field] = _normalize_optional_utc(patch[ts_field])

            if "title" in patch and patch["title"] is not None:
                cleaned = patch["title"].strip()
                if not cleaned:
                    raise ValidationError("Task title cannot be empty.")
                patch["title"] = cleaned

            if "description" in patch and patch["description"] is not None:
                patch["description"] = patch["description"].strip()

            if "is_archived" in patch and patch["is_archived"] is not None:
                patch["is_archived"] = 1 if patch["is_archived"] else 0

            updated.update(patch)
            _validate_planned_window(updated["planned_start_utc"], updated["planned_end_utc"])

            ensure_foreign_refs_exist(
                conn,
                category_id=patch.get("category_id"),
                goal_id=patch.get("goal_id"),
                project_id=patch.get("project_id"),
                parent_task_id=patch.get("parent_task_id"),
            )
            if "parent_task_id" in patch and has_parent_cycle(conn, task_id, patch["parent_task_id"]):
                raise ConflictError("Parent task reference creates a cycle.", code="parent_cycle")

            # Enforce dependency readiness before scheduling or completing
            scheduling_changed = (
                "planned_start_utc" in patch or "planned_end_utc" in patch
            ) and (updated["planned_start_utc"] is not None or updated["planned_end_utc"] is not None)
            completing = patch.get("status") == "completed" and existing["status"] != "completed"
            if (scheduling_changed or completing) and not allow_incomplete:
                blocking = conn.execute(
                    """
                    SELECT req.id, req.title
                    FROM task_dependencies td
                    JOIN tasks req ON req.id = td.depends_on_task_id
                    WHERE td.task_id = ? AND req.status != 'completed';
                    """,
                    (task_id,),
                ).fetchall()
                if blocking:
                    raise ConflictError(
                        "Cannot schedule or complete task until all prerequisite dependencies are completed.",
                        code="dependency_not_completed",
                        details={"blocking_task_ids": [b["id"] for b in blocking]},
                    )

            # Completed timestamp transition
            if updated["status"] == "completed" and existing["status"] != "completed":
                updated["completed_at"] = now_iso
            elif updated["status"] != "completed":
                updated["completed_at"] = None

            # Record history for audited fields
            for field in AUDITED_TASK_FIELDS:
                if existing[field] != updated[field]:
                    record_task_history(
                        conn,
                        task_id=task_id,
                        field_name=field,
                        old_value=existing[field],
                        new_value=updated[field],
                    )

            conn.execute(
                """
                UPDATE tasks SET
                    title = ?, description = ?, category_id = ?, status = ?, priority = ?,
                    planned_start_utc = ?, planned_end_utc = ?, deadline_utc = ?,
                    estimated_minutes = ?, goal_id = ?, project_id = ?, parent_task_id = ?,
                    energy_level = ?, is_archived = ?, sort_order = ?,
                    updated_at = ?, completed_at = ?
                WHERE id = ?;
                """,
                (
                    updated["title"],
                    updated["description"],
                    updated["category_id"],
                    updated["status"],
                    updated["priority"],
                    updated["planned_start_utc"],
                    updated["planned_end_utc"],
                    updated["deadline_utc"],
                    updated["estimated_minutes"],
                    updated["goal_id"],
                    updated["project_id"],
                    updated["parent_task_id"],
                    updated["energy_level"],
                    updated["is_archived"],
                    updated["sort_order"],
                    now_iso,
                    updated["completed_at"],
                    task_id,
                ),
            )

            if tag_names is not None:
                sync_task_tags(conn, task_id, tag_names)

            # Refresh relative reminders if deadline or planned start changed
            if "deadline_utc" in patch or "planned_start_utc" in patch:
                self._sync_relative_reminders_in_tx(
                    conn,
                    task_id=task_id,
                    new_anchor=updated["deadline_utc"] or updated["planned_start_utc"],
                    now_iso=now_iso,
                )

            # Handle recurrence progression when task transitions to completed
            if updated["status"] == "completed" and existing["status"] != "completed":
                self._advance_recurrence_on_completion_in_tx(conn, task_id, now_iso)

            for gid in {existing["goal_id"], updated["goal_id"]}:
                recalculate_goal_progress_in_tx(conn, gid, now_iso)
            for pid in {existing["project_id"], updated["project_id"]}:
                recalculate_project_progress_in_tx(conn, pid, now_iso)

            row = conn.execute("SELECT * FROM tasks WHERE id = ?;", (task_id,)).fetchone()
            return hydrate_tasks(conn, [row])[0]

    def delete_task(self, task_id: str) -> None:
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            row = self._get_task_row_or_404(conn, task_id)
            goal_id = row["goal_id"]
            project_id = row["project_id"]
            conn.execute("DELETE FROM tasks WHERE id = ?;", (task_id,))
            recalculate_goal_progress_in_tx(conn, goal_id, now_iso)
            recalculate_project_progress_in_tx(conn, project_id, now_iso)

    # --- Subtasks ---
    def list_subtasks(self, task_id: str) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            self._get_task_row_or_404(conn, task_id)
            rows = conn.execute(
                "SELECT * FROM subtasks WHERE task_id = ? ORDER BY sort_order ASC, created_at ASC;",
                (task_id,),
            ).fetchall()
            return [_format_subtask(r) for r in rows]

    def create_subtask(self, task_id: str, payload: SubtaskCreateRequest) -> dict[str, Any]:
        sub_id = new_id()
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            self._get_task_row_or_404(conn, task_id)
            conn.execute(
                """
                INSERT INTO subtasks (id, task_id, title, is_completed, sort_order, created_at, updated_at)
                VALUES (?, ?, ?, 0, ?, ?, ?);
                """,
                (sub_id, task_id, payload.title, payload.sort_order, now_iso, now_iso),
            )
            row = conn.execute("SELECT * FROM subtasks WHERE id = ?;", (sub_id,)).fetchone()
            return _format_subtask(row)

    def update_subtask(self, task_id: str, subtask_id: str, payload: SubtaskUpdateRequest) -> dict[str, Any]:
        patch = payload.model_dump(exclude_none=True)
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT * FROM subtasks WHERE id = ? AND task_id = ?;",
                (subtask_id, task_id),
            ).fetchone()
            if row is None:
                raise NotFoundError(f"Subtask '{subtask_id}' not found.", code="subtask_not_found")

            title = patch.get("title", row["title"]).strip()
            if not title:
                raise ValidationError("Subtask title cannot be empty.")
            is_completed = 1 if patch.get("is_completed", bool(row["is_completed"])) else 0
            completed_at = now_iso if is_completed and not row["is_completed"] else (
                None if not is_completed else row["completed_at"]
            )
            sort_order = patch.get("sort_order", row["sort_order"])

            conn.execute(
                """
                UPDATE subtasks SET title = ?, is_completed = ?, sort_order = ?, updated_at = ?, completed_at = ?
                WHERE id = ?;
                """,
                (title, is_completed, sort_order, now_iso, completed_at, subtask_id),
            )
            updated = conn.execute("SELECT * FROM subtasks WHERE id = ?;", (subtask_id,)).fetchone()
            return _format_subtask(updated)

    def delete_subtask(self, task_id: str, subtask_id: str) -> None:
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT id FROM subtasks WHERE id = ? AND task_id = ?;",
                (subtask_id, task_id),
            ).fetchone()
            if row is None:
                raise NotFoundError(f"Subtask '{subtask_id}' not found.", code="subtask_not_found")
            conn.execute("DELETE FROM subtasks WHERE id = ?;", (subtask_id,))

    # --- Dependencies ---
    def list_dependencies(self, task_id: str) -> dict[str, Any]:
        task = self.get_task(task_id)
        return {"blocked_by": task["blocked_by"], "blocking": task["blocking"]}

    def add_dependency(self, task_id: str, payload: DependencyCreateRequest) -> dict[str, Any]:
        if task_id == payload.depends_on_task_id:
            raise ValidationError("A task cannot depend on itself.", code="self_dependency")

        dep_id = new_id()
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            self._get_task_row_or_404(conn, task_id)
            prereq = self._get_task_row_or_404(conn, payload.depends_on_task_id)
            existing = conn.execute(
                "SELECT id FROM task_dependencies WHERE task_id = ? AND depends_on_task_id = ?;",
                (task_id, payload.depends_on_task_id),
            ).fetchone()
            if existing is not None:
                raise ConflictError("Dependency already exists.", code="duplicate_dependency")
            if has_dependency_cycle(conn, task_id, payload.depends_on_task_id):
                raise ConflictError(
                    "Adding this dependency creates a circular dependency cycle.",
                    code="dependency_cycle",
                )
            conn.execute(
                """
                INSERT INTO task_dependencies (id, task_id, depends_on_task_id, dependency_type, created_at)
                VALUES (?, ?, ?, ?, ?);
                """,
                (dep_id, task_id, payload.depends_on_task_id, payload.dependency_type, now_iso),
            )
            record_task_history(
                conn,
                task_id=task_id,
                field_name="dependency_added",
                old_value=None,
                new_value=payload.depends_on_task_id,
            )
            return {
                "id": dep_id,
                "task_id": task_id,
                "depends_on_task_id": payload.depends_on_task_id,
                "dependency_type": payload.dependency_type,
                "title": prereq["title"],
                "status": prereq["status"],
                "created_at": now_iso,
            }

    def remove_dependency(self, task_id: str, depends_on_task_id: str) -> None:
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT id FROM task_dependencies WHERE task_id = ? AND depends_on_task_id = ?;",
                (task_id, depends_on_task_id),
            ).fetchone()
            if row is None:
                raise NotFoundError("Dependency not found.", code="dependency_not_found")
            conn.execute("DELETE FROM task_dependencies WHERE id = ?;", (row["id"],))
            record_task_history(
                conn,
                task_id=task_id,
                field_name="dependency_removed",
                old_value=depends_on_task_id,
                new_value=None,
            )

    # --- Reminders ---
    def _insert_reminder_in_tx(
        self,
        conn,
        *,
        task_id: str,
        deadline_utc: str | None,
        planned_start_utc: str | None,
        payload: ReminderCreateRequest,
        now_iso: str,
    ) -> dict[str, Any]:
        if payload.remind_at_utc is not None:
            remind_at = format_utc_iso(parse_utc_iso(payload.remind_at_utc))
        elif payload.offset_minutes is not None:
            anchor = deadline_utc or planned_start_utc
            if not anchor:
                raise ValidationError(
                    "Task must have a deadline or planned start time for a relative reminder.",
                    code="missing_anchor_time",
                )
            remind_dt = parse_utc_iso(anchor) + timedelta(minutes=payload.offset_minutes)
            remind_at = format_utc_iso(remind_dt)
        else:
            raise ValidationError(
                "Provide either 'remind_at_utc' or 'offset_minutes'.",
                code="invalid_reminder",
            )

        rem_id = new_id()
        conn.execute(
            """
            INSERT INTO reminders (
                id, entity_type, entity_id, task_id, remind_at_utc, offset_minutes,
                channel, sound_enabled, is_sent, is_dismissed, created_at, updated_at
            ) VALUES (?, 'task', ?, ?, ?, ?, ?, ?, 0, 0, ?, ?);
            """,
            (
                rem_id,
                task_id,
                task_id,
                remind_at,
                payload.offset_minutes,
                payload.channel,
                1 if payload.sound_enabled else 0,
                now_iso,
                now_iso,
            ),
        )
        row = conn.execute("SELECT * FROM reminders WHERE id = ?;", (rem_id,)).fetchone()
        return _format_reminder(row)

    @staticmethod
    def _sync_relative_reminders_in_tx(
        conn,
        *,
        task_id: str,
        new_anchor: str | None,
        now_iso: str,
    ) -> None:
        if not new_anchor:
            return
        anchor_dt = parse_utc_iso(new_anchor)
        rows = conn.execute(
            "SELECT id, offset_minutes FROM reminders WHERE task_id = ? AND offset_minutes IS NOT NULL AND is_sent = 0;",
            (task_id,),
        ).fetchall()
        for r in rows:
            shifted = format_utc_iso(anchor_dt + timedelta(minutes=int(r["offset_minutes"])))
            conn.execute(
                "UPDATE reminders SET remind_at_utc = ?, updated_at = ? WHERE id = ?;",
                (shifted, now_iso, r["id"]),
            )

    def list_reminders(self, task_id: str) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            self._get_task_row_or_404(conn, task_id)
            rows = conn.execute(
                "SELECT * FROM reminders WHERE task_id = ? ORDER BY remind_at_utc ASC;",
                (task_id,),
            ).fetchall()
            return [_format_reminder(r) for r in rows]

    def add_reminder(self, task_id: str, payload: ReminderCreateRequest) -> dict[str, Any]:
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            task = self._get_task_row_or_404(conn, task_id)
            return self._insert_reminder_in_tx(
                conn,
                task_id=task_id,
                deadline_utc=task["deadline_utc"],
                planned_start_utc=task["planned_start_utc"],
                payload=payload,
                now_iso=now_iso,
            )

    def delete_reminder(self, task_id: str, reminder_id: str) -> None:
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT id FROM reminders WHERE id = ? AND task_id = ?;",
                (reminder_id, task_id),
            ).fetchone()
            if row is None:
                raise NotFoundError(f"Reminder '{reminder_id}' not found.", code="reminder_not_found")
            conn.execute("DELETE FROM reminders WHERE id = ?;", (reminder_id,))

    # --- Recurrence ---
    def _upsert_recurrence_in_tx(
        self,
        conn,
        *,
        task_id: str,
        anchor_utc: str,
        payload: RecurrenceRuleUpsertRequest,
        now_iso: str,
    ) -> dict[str, Any]:
        end_date = _normalize_optional_utc(payload.end_date_utc)
        next_occ = compute_next_occurrence(
            anchor_utc,
            frequency=payload.frequency,
            interval_value=payload.interval_value,
            days_of_week=list(payload.days_of_week),
            day_of_month=payload.day_of_month,
            month_of_year=payload.month_of_year,
            custom_pattern=payload.custom_pattern,
        )
        existing = conn.execute("SELECT id, occurrences_created FROM recurrence_rules WHERE task_id = ?;", (task_id,)).fetchone()
        if existing is not None:
            conn.execute(
                """
                UPDATE recurrence_rules SET
                    frequency = ?, interval_value = ?, days_of_week_json = ?,
                    day_of_month = ?, month_of_year = ?, custom_pattern_json = ?,
                    max_occurrences = ?, end_date_utc = ?, next_occurrence_utc = ?,
                    is_active = ?, updated_at = ?
                WHERE id = ?;
                """,
                (
                    payload.frequency,
                    payload.interval_value,
                    json.dumps(list(payload.days_of_week)),
                    payload.day_of_month,
                    payload.month_of_year,
                    json.dumps(payload.custom_pattern),
                    payload.max_occurrences,
                    end_date,
                    next_occ,
                    1 if payload.is_active else 0,
                    now_iso,
                    existing["id"],
                ),
            )
            rule_id = existing["id"]
        else:
            rule_id = new_id()
            conn.execute(
                """
                INSERT INTO recurrence_rules (
                    id, task_id, frequency, interval_value, days_of_week_json,
                    day_of_month, month_of_year, custom_pattern_json,
                    max_occurrences, end_date_utc, occurrences_created,
                    next_occurrence_utc, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?);
                """,
                (
                    rule_id,
                    task_id,
                    payload.frequency,
                    payload.interval_value,
                    json.dumps(list(payload.days_of_week)),
                    payload.day_of_month,
                    payload.month_of_year,
                    json.dumps(payload.custom_pattern),
                    payload.max_occurrences,
                    end_date,
                    next_occ,
                    1 if payload.is_active else 0,
                    now_iso,
                    now_iso,
                ),
            )
        row = conn.execute("SELECT * FROM recurrence_rules WHERE id = ?;", (rule_id,)).fetchone()
        return parse_rule_json_fields(row)

    def _advance_recurrence_on_completion_in_tx(
        self,
        conn,
        task_id: str,
        now_iso: str,
        *,
        occurrence_status: str = "completed",
    ) -> None:
        rule = conn.execute(
            "SELECT * FROM recurrence_rules WHERE task_id = ? AND is_active = 1;",
            (task_id,),
        ).fetchone()
        if rule is None:
            return

        task = conn.execute("SELECT * FROM tasks WHERE id = ?;", (task_id,)).fetchone()
        anchor = task["deadline_utc"] or task["planned_start_utc"] or now_iso
        occ_id = new_id()
        conn.execute(
            """
            INSERT INTO recurrence_occurrences (
                id, recurrence_rule_id, task_id, occurrence_at_utc, status, completed_at_utc, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, '', ?);
            """,
            (
                occ_id,
                rule["id"],
                task_id,
                anchor,
                occurrence_status,
                now_iso if occurrence_status == "completed" else None,
                now_iso,
            ),
        )

        new_count = int(rule["occurrences_created"]) + 1
        days_list = json.loads(rule["days_of_week_json"] or "[]")
        custom_pat = json.loads(rule["custom_pattern_json"] or "{}")
        next_occ = compute_next_occurrence(
            anchor,
            frequency=rule["frequency"],
            interval_value=rule["interval_value"],
            days_of_week=days_list,
            day_of_month=rule["day_of_month"],
            month_of_year=rule["month_of_year"],
            custom_pattern=custom_pat,
        )

        reached = has_reached_recurrence_limit(
            occurrences_created=new_count,
            max_occurrences=rule["max_occurrences"],
            next_occurrence_utc=next_occ,
            end_date_utc=rule["end_date_utc"],
        )

        if reached:
            conn.execute(
                """
                UPDATE recurrence_rules
                SET occurrences_created = ?, next_occurrence_utc = NULL, is_active = 0, updated_at = ?
                WHERE id = ?;
                """,
                (new_count, now_iso, rule["id"]),
            )
            return

        # Shift planned dates and deadline forward by exact delta and reopen task for next cycle
        delta = parse_utc_iso(next_occ) - parse_utc_iso(anchor)
        new_start = format_utc_iso(parse_utc_iso(task["planned_start_utc"]) + delta) if task["planned_start_utc"] else None
        new_end = format_utc_iso(parse_utc_iso(task["planned_end_utc"]) + delta) if task["planned_end_utc"] else None
        new_deadline = format_utc_iso(parse_utc_iso(task["deadline_utc"]) + delta) if task["deadline_utc"] else next_occ

        conn.execute(
            """
            UPDATE tasks
            SET status = 'pending', completed_at = NULL,
                planned_start_utc = ?, planned_end_utc = ?, deadline_utc = ?, updated_at = ?
            WHERE id = ?;
            """,
            (new_start, new_end, new_deadline, now_iso, task_id),
        )
        # Recompute following occurrence after next_occ
        following = compute_next_occurrence(
            new_deadline or new_start or next_occ,
            frequency=rule["frequency"],
            interval_value=rule["interval_value"],
            days_of_week=days_list,
            day_of_month=rule["day_of_month"],
            month_of_year=rule["month_of_year"],
            custom_pattern=custom_pat,
        )
        conn.execute(
            """
            UPDATE recurrence_rules
            SET occurrences_created = ?, next_occurrence_utc = ?, updated_at = ?
            WHERE id = ?;
            """,
            (new_count, following, now_iso, rule["id"]),
        )
        self._sync_relative_reminders_in_tx(
            conn,
            task_id=task_id,
            new_anchor=new_deadline or new_start,
            now_iso=now_iso,
        )
        record_task_history(
            conn,
            task_id=task_id,
            field_name="recurrence_advanced",
            old_value=anchor,
            new_value=new_deadline,
            change_source="system",
        )

    def set_recurrence(self, task_id: str, payload: RecurrenceRuleUpsertRequest) -> dict[str, Any]:
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            task = self._get_task_row_or_404(conn, task_id)
            anchor = task["deadline_utc"] or task["planned_start_utc"] or now_iso
            return self._upsert_recurrence_in_tx(
                conn,
                task_id=task_id,
                anchor_utc=anchor,
                payload=payload,
                now_iso=now_iso,
            )

    def delete_recurrence(self, task_id: str) -> None:
        with self.db.transaction() as conn:
            self._get_task_row_or_404(conn, task_id)
            conn.execute("DELETE FROM recurrence_rules WHERE task_id = ?;", (task_id,))

    def list_recurrence_occurrences(self, task_id: str) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            self._get_task_row_or_404(conn, task_id)
            rows = conn.execute(
                "SELECT * FROM recurrence_occurrences WHERE task_id = ? ORDER BY occurrence_at_utc DESC, rowid DESC;",
                (task_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def skip_recurrence_occurrence(self, task_id: str) -> dict[str, Any]:
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            self._get_task_row_or_404(conn, task_id)
            rule = conn.execute(
                "SELECT id FROM recurrence_rules WHERE task_id = ? AND is_active = 1;",
                (task_id,),
            ).fetchone()
            if rule is None:
                raise NotFoundError("Active recurrence rule not found for task.", code="recurrence_not_found")
            self._advance_recurrence_on_completion_in_tx(
                conn, task_id, now_iso, occurrence_status="skipped"
            )
            row = conn.execute("SELECT * FROM tasks WHERE id = ?;", (task_id,)).fetchone()
            return hydrate_tasks(conn, [row])[0]

    # --- Timer & Actual Time Logs ---
    @staticmethod
    def _recompute_actual_minutes_in_tx(conn, task_id: str, now_iso: str) -> int:
        total_row = conn.execute(
            "SELECT COALESCE(SUM(duration_seconds), 0) AS total_sec FROM task_time_logs WHERE task_id = ?;",
            (task_id,),
        ).fetchone()
        total_sec = int(total_row["total_sec"]) if total_row else 0
        minutes = int(round(total_sec / 60))
        conn.execute(
            "UPDATE tasks SET actual_minutes = ?, updated_at = ? WHERE id = ?;",
            (minutes, now_iso, task_id),
        )
        return minutes

    def start_timer(self, task_id: str) -> dict[str, Any]:
        now_iso = utc_now_iso()
        log_id = new_id()
        with self.db.transaction() as conn:
            task = self._get_task_row_or_404(conn, task_id)
            running = conn.execute(
                "SELECT id FROM task_time_logs WHERE task_id = ? AND ended_at_utc IS NULL;",
                (task_id,),
            ).fetchone()
            if running is not None:
                raise ConflictError("Timer is already running for this task.", code="timer_already_running")

            conn.execute(
                """
                INSERT INTO task_time_logs (
                    id, task_id, started_at_utc, ended_at_utc, duration_seconds, is_manual, note, created_at, updated_at
                ) VALUES (?, ?, ?, NULL, 0, 0, '', ?, ?);
                """,
                (log_id, task_id, now_iso, now_iso, now_iso),
            )
            if task["status"] == "pending":
                conn.execute(
                    "UPDATE tasks SET status = 'in_progress', updated_at = ? WHERE id = ?;",
                    (now_iso, task_id),
                )
                record_task_history(conn, task_id=task_id, field_name="status", old_value="pending", new_value="in_progress")

            row = conn.execute("SELECT * FROM task_time_logs WHERE id = ?;", (log_id,)).fetchone()
            return _format_time_log(row)

    def stop_timer(self, task_id: str, note: str = "") -> dict[str, Any]:
        now = utc_now()
        now_iso = format_utc_iso(now)
        with self.db.transaction() as conn:
            self._get_task_row_or_404(conn, task_id)
            running = conn.execute(
                "SELECT * FROM task_time_logs WHERE task_id = ? AND ended_at_utc IS NULL;",
                (task_id,),
            ).fetchone()
            if running is None:
                raise NotFoundError("No active timer is running for this task.", code="timer_not_running")

            started = parse_utc_iso(running["started_at_utc"])
            duration_sec = max(0, int((now - started).total_seconds()))
            conn.execute(
                """
                UPDATE task_time_logs
                SET ended_at_utc = ?, duration_seconds = ?, note = ?, updated_at = ?
                WHERE id = ?;
                """,
                (now_iso, duration_sec, note.strip(), now_iso, running["id"]),
            )
            self._recompute_actual_minutes_in_tx(conn, task_id, now_iso)
            row = conn.execute("SELECT * FROM task_time_logs WHERE id = ?;", (running["id"],)).fetchone()
            return _format_time_log(row)

    def add_manual_time_log(self, task_id: str, payload: TimeLogCreateRequest) -> dict[str, Any]:
        now = utc_now()
        now_iso = format_utc_iso(now)

        if payload.duration_minutes is not None:
            duration_sec = payload.duration_minutes * 60
            ended_iso = _normalize_optional_utc(payload.ended_at_utc) or now_iso
            started_iso = (
                _normalize_optional_utc(payload.started_at_utc)
                or format_utc_iso(parse_utc_iso(ended_iso) - timedelta(seconds=duration_sec))
            )
        elif payload.started_at_utc and payload.ended_at_utc:
            started_dt = parse_utc_iso(payload.started_at_utc)
            ended_dt = parse_utc_iso(payload.ended_at_utc)
            if ended_dt <= started_dt:
                raise ValidationError("ended_at_utc must be after started_at_utc.")
            started_iso = format_utc_iso(started_dt)
            ended_iso = format_utc_iso(ended_dt)
            duration_sec = int((ended_dt - started_dt).total_seconds())
        else:
            raise ValidationError(
                "Provide either 'duration_minutes' or both 'started_at_utc' and 'ended_at_utc'."
            )

        log_id = new_id()
        with self.db.transaction() as conn:
            self._get_task_row_or_404(conn, task_id)
            conn.execute(
                """
                INSERT INTO task_time_logs (
                    id, task_id, started_at_utc, ended_at_utc, duration_seconds, is_manual, note, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?);
                """,
                (log_id, task_id, started_iso, ended_iso, duration_sec, payload.note.strip(), now_iso, now_iso),
            )
            self._recompute_actual_minutes_in_tx(conn, task_id, now_iso)
            row = conn.execute("SELECT * FROM task_time_logs WHERE id = ?;", (log_id,)).fetchone()
            return _format_time_log(row)

    def list_time_logs(self, task_id: str) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            self._get_task_row_or_404(conn, task_id)
            rows = conn.execute(
                "SELECT * FROM task_time_logs WHERE task_id = ? ORDER BY started_at_utc DESC;",
                (task_id,),
            ).fetchall()
            return [_format_time_log(r) for r in rows]

    def list_history(self, task_id: str) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            self._get_task_row_or_404(conn, task_id)
            rows = conn.execute(
                "SELECT * FROM task_history WHERE task_id = ? ORDER BY changed_at DESC, rowid DESC;",
                (task_id,),
            ).fetchall()
            return [dict(r) for r in rows]
