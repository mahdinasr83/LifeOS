"""Calendar, Events, Availability, Time Blocking, and Deterministic Scheduler Service."""

from __future__ import annotations

import calendar as py_calendar
import json
from dataclasses import asdict
from datetime import date, datetime, time, timedelta
from typing import Any

from backend.core.database import DatabaseManager, new_id, utc_now, utc_now_iso
from backend.core.exceptions import ConflictError, NotFoundError, ValidationError
from backend.core.jalali import (
    date_to_jalali,
    dual_date_info,
    jalali_month_days,
    jalali_to_gregorian,
    saturday_week_bounds,
)
from backend.core.scheduler_engine import (
    OccupiedInterval,
    TaskCandidate,
    compute_free_slots_for_day,
    detect_window_conflicts,
    minutes_to_hhmm,
    propose_schedule,
    resolve_day_availability_segments,
)
from backend.core.timezone import (
    DEFAULT_TIMEZONE,
    format_utc_iso,
    local_to_utc,
    now_in_timezone,
    parse_utc_iso,
    resolve_timezone,
    utc_to_local,
)
from backend.modules.calendar.schemas import (
    AvailabilityExceptionCreateRequest,
    AvailabilityRuleCreateRequest,
    AvailabilityRuleUpdateRequest,
    ConflictCheckRequest,
    EventCreateRequest,
    EventUpdateRequest,
    RescheduleMissedRequest,
    ScheduleApplyRequest,
    ScheduleSuggestRequest,
    TimeBlockCreateRequest,
    TimeBlockUpdateRequest,
    validate_time_range_hhmm,
)
from backend.modules.tasks.repository import ensure_foreign_refs_exist, record_task_history


def _format_event(row, cat_map: dict[str, dict]) -> dict[str, Any]:
    cat = cat_map.get(row["category_id"]) if row["category_id"] else None
    return {
        "id": row["id"],
        "title": row["title"],
        "description": row["description"],
        "category_id": row["category_id"],
        "category_name": cat["name"] if cat else None,
        "category_color": cat["color"] if cat else None,
        "start_at_utc": row["start_at_utc"],
        "end_at_utc": row["end_at_utc"],
        "all_day": bool(row["all_day"]),
        "is_fixed": bool(row["is_fixed"]),
        "location": row["location"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _format_time_block(row, cat_map: dict[str, dict], task_map: dict[str, dict]) -> dict[str, Any]:
    cat_id = row["category_id"]
    t_info = task_map.get(row["task_id"]) if row["task_id"] else None
    if not cat_id and t_info:
        cat_id = t_info.get("category_id")
    cat = cat_map.get(cat_id) if cat_id else None
    return {
        "id": row["id"],
        "task_id": row["task_id"],
        "task_status": t_info["status"] if t_info else None,
        "task_priority": t_info["priority"] if t_info else None,
        "event_id": row["event_id"],
        "title": row["title"],
        "category_id": cat_id,
        "category_name": cat["name"] if cat else None,
        "category_color": cat["color"] if cat else None,
        "start_at_utc": row["start_at_utc"],
        "end_at_utc": row["end_at_utc"],
        "block_source": row["block_source"],
        "is_locked": bool(row["is_locked"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _format_rule(row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "day_of_week": row["day_of_week"],
        "start_time_local": row["start_time_local"],
        "end_time_local": row["end_time_local"],
        "availability_type": row["availability_type"],
        "rule_kind": row["rule_kind"],
        "allowed_category_id": row["allowed_category_id"],
        "is_active": bool(row["is_active"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


class CalendarService:
    """Orchestrates calendar views, availability rules, events, time blocks, and deterministic scheduling."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def _get_user_calendar_settings(self, conn) -> dict[str, str]:
        rows = conn.execute(
            "SELECT key, value_json FROM settings WHERE key IN ('general.timezone', 'general.calendar', 'schedule.daily_energy_default');"
        ).fetchall()
        raw = {r["key"]: json.loads(r["value_json"]) for r in rows}
        return {
            "timezone": raw.get("general.timezone", DEFAULT_TIMEZONE),
            "calendar": raw.get("general.calendar", "jalali"),
            "daily_energy": raw.get("schedule.daily_energy_default", "medium"),
        }

    def _load_availability_data(self, conn) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        rules = [
            _format_rule(r)
            for r in conn.execute(
                "SELECT * FROM availability_rules ORDER BY day_of_week, start_time_local;"
            ).fetchall()
        ]
        exceptions = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM availability_exceptions ORDER BY exception_date_local, start_time_local;"
            ).fetchall()
        ]
        return rules, exceptions

    def _load_occupied_intervals(
        self,
        conn,
        range_start_utc: str | None = None,
        range_end_utc: str | None = None,
    ) -> list[OccupiedInterval]:
        occupied: list[OccupiedInterval] = []
        if range_start_utc and range_end_utc:
            events = conn.execute(
                "SELECT id, title, start_at_utc, end_at_utc, category_id, is_fixed, all_day FROM events WHERE end_at_utc > ? AND start_at_utc < ?;",
                (range_start_utc, range_end_utc),
            ).fetchall()
            blocks = conn.execute(
                "SELECT id, title, start_at_utc, end_at_utc, category_id FROM time_blocks WHERE end_at_utc > ? AND start_at_utc < ?;",
                (range_start_utc, range_end_utc),
            ).fetchall()
        else:
            events = conn.execute(
                "SELECT id, title, start_at_utc, end_at_utc, category_id, is_fixed, all_day FROM events;"
            ).fetchall()
            blocks = conn.execute(
                "SELECT id, title, start_at_utc, end_at_utc, category_id FROM time_blocks;"
            ).fetchall()

        for ev in events:
            if ev["is_fixed"] and not ev["all_day"]:
                occupied.append(
                    OccupiedInterval(
                        kind="event",
                        id=ev["id"],
                        title=ev["title"],
                        start_utc=parse_utc_iso(ev["start_at_utc"]),
                        end_utc=parse_utc_iso(ev["end_at_utc"]),
                        category_id=ev["category_id"],
                    )
                )
        for blk in blocks:
            occupied.append(
                OccupiedInterval(
                    kind="time_block",
                    id=blk["id"],
                    title=blk["title"],
                    start_utc=parse_utc_iso(blk["start_at_utc"]),
                    end_utc=parse_utc_iso(blk["end_at_utc"]),
                    category_id=blk["category_id"],
                )
            )
        return occupied

    def _compute_view_bounds(
        self,
        *,
        view: str,
        anchor: date,
        calendar_mode: str,
    ) -> tuple[date, date]:
        if view == "day":
            return anchor, anchor
        if view == "week":
            return saturday_week_bounds(anchor)
        if view == "agenda":
            return anchor, anchor + timedelta(days=13)
        if view == "month":
            if calendar_mode == "jalali":
                j = date_to_jalali(anchor)
                first_g = jalali_to_gregorian(j.year, j.month, 1)
                last_day = jalali_month_days(j.year, j.month)
                last_g = jalali_to_gregorian(j.year, j.month, last_day)
                return first_g, last_g
            first_g = anchor.replace(day=1)
            last_day = py_calendar.monthrange(anchor.year, anchor.month)[1]
            return first_g, anchor.replace(day=last_day)
        raise ValidationError(f"Unsupported calendar view '{view}'.")

    # --- Calendar View ---
    def get_calendar_view(
        self,
        *,
        view: str = "week",
        anchor_date_str: str | None = None,
        calendar_mode_override: str | None = None,
    ) -> dict[str, Any]:
        with self.db.connection() as conn:
            cfg = self._get_user_calendar_settings(conn)
            tz_name = cfg["timezone"]
            cal_mode = calendar_mode_override or cfg["calendar"]

            if anchor_date_str:
                try:
                    anchor = date.fromisoformat(anchor_date_str.strip())
                except ValueError as exc:
                    raise ValidationError("anchor_date must be YYYY-MM-DD.") from exc
            else:
                anchor = now_in_timezone(tz_name).date()

            start_date, end_date = self._compute_view_bounds(
                view=view, anchor=anchor, calendar_mode=cal_mode
            )

            tz = resolve_timezone(tz_name)
            range_start_local = datetime.combine(start_date, time(0, 0), tzinfo=tz)
            range_end_local = datetime.combine(end_date + timedelta(days=1), time(0, 0), tzinfo=tz)
            range_start_utc = format_utc_iso(range_start_local)
            range_end_utc = format_utc_iso(range_end_local)

            cat_map = {
                r["id"]: dict(r)
                for r in conn.execute("SELECT id, name, color FROM categories;").fetchall()
            }
            task_map = {
                r["id"]: dict(r)
                for r in conn.execute("SELECT id, title, status, priority, category_id FROM tasks;").fetchall()
            }

            event_rows = conn.execute(
                "SELECT * FROM events WHERE end_at_utc > ? AND start_at_utc < ? ORDER BY start_at_utc ASC;",
                (range_start_utc, range_end_utc),
            ).fetchall()
            block_rows = conn.execute(
                "SELECT * FROM time_blocks WHERE end_at_utc > ? AND start_at_utc < ? ORDER BY start_at_utc ASC;",
                (range_start_utc, range_end_utc),
            ).fetchall()
            deadline_rows = conn.execute(
                """
                SELECT id, title, category_id, status, priority, deadline_utc, estimated_minutes
                FROM tasks
                WHERE is_archived = 0 AND deadline_utc IS NOT NULL
                  AND deadline_utc >= ? AND deadline_utc < ?
                ORDER BY deadline_utc ASC;
                """,
                (range_start_utc, range_end_utc),
            ).fetchall()
            unscheduled_rows = conn.execute(
                """
                SELECT t.*
                FROM tasks t
                WHERE t.is_archived = 0
                  AND t.status != 'completed'
                  AND t.planned_start_utc IS NULL
                  AND NOT EXISTS (SELECT 1 FROM time_blocks tb WHERE tb.task_id = t.id)
                ORDER BY
                  CASE t.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END,
                  COALESCE(t.deadline_utc, '9999-12-31T23:59:59Z') ASC;
                """
            ).fetchall()

            rules, exceptions = self._load_availability_data(conn)
            occupied = self._load_occupied_intervals(conn, range_start_utc, range_end_utc)

            days: list[dict[str, Any]] = []
            cur = start_date
            while cur <= end_date:
                segs = resolve_day_availability_segments(cur, rules, exceptions)
                free_slots = compute_free_slots_for_day(
                    cur,
                    weekly_rules=rules,
                    exceptions=exceptions,
                    occupied=occupied,
                    tz_name=tz_name,
                )
                days.append(
                    {
                        "date_local": cur.isoformat(),
                        "dual_date": dual_date_info(cur, tz_name),
                        "availability": [
                            {
                                "start_time_local": minutes_to_hhmm(s.start_min),
                                "end_time_local": minutes_to_hhmm(s.end_min),
                                "availability_type": s.availability_type,
                                "allowed_category_id": s.allowed_category_id,
                                "source_title": s.source_title,
                            }
                            for s in segs
                        ],
                        "free_slots": free_slots,
                    }
                )
                cur += timedelta(days=1)

            now_dt = utc_now()
            deadlines = []
            for drow in deadline_rows:
                cat = cat_map.get(drow["category_id"]) if drow["category_id"] else None
                deadlines.append(
                    {
                        "task_id": drow["id"],
                        "title": drow["title"],
                        "status": drow["status"],
                        "priority": drow["priority"],
                        "category_id": drow["category_id"],
                        "category_color": cat["color"] if cat else None,
                        "deadline_utc": drow["deadline_utc"],
                        "is_overdue": drow["status"] != "completed" and parse_utc_iso(drow["deadline_utc"]) < now_dt,
                    }
                )

            unscheduled = []
            for urow in unscheduled_rows:
                cat = cat_map.get(urow["category_id"]) if urow["category_id"] else None
                unscheduled.append(
                    {
                        "id": urow["id"],
                        "title": urow["title"],
                        "category_id": urow["category_id"],
                        "category_color": cat["color"] if cat else None,
                        "priority": urow["priority"],
                        "status": urow["status"],
                        "estimated_minutes": urow["estimated_minutes"],
                        "deadline_utc": urow["deadline_utc"],
                        "energy_level": urow["energy_level"],
                    }
                )

        return {
            "view": view,
            "calendar_mode": cal_mode,
            "timezone": tz_name,
            "anchor_date": anchor.isoformat(),
            "range_start_local": start_date.isoformat(),
            "range_end_local": end_date.isoformat(),
            "range_start_utc": range_start_utc,
            "range_end_utc": range_end_utc,
            "days": days,
            "events": [_format_event(e, cat_map) for e in event_rows],
            "time_blocks": [_format_time_block(b, cat_map, task_map) for b in block_rows],
            "deadlines": deadlines,
            "unscheduled_tasks": unscheduled,
        }

    # --- Availability Rules & Exceptions ---
    def get_availability(self) -> dict[str, Any]:
        with self.db.connection() as conn:
            rules, exceptions = self._load_availability_data(conn)
            return {"rules": rules, "exceptions": exceptions}

    def create_availability_rule(self, payload: AvailabilityRuleCreateRequest) -> dict[str, Any]:
        try:
            validate_time_range_hhmm(payload.start_time_local, payload.end_time_local)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

        rule_id = new_id()
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            ensure_foreign_refs_exist(conn, category_id=payload.allowed_category_id)
            conn.execute(
                """
                INSERT INTO availability_rules (
                    id, title, day_of_week, start_time_local, end_time_local,
                    availability_type, rule_kind, allowed_category_id, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    rule_id,
                    payload.title.strip(),
                    payload.day_of_week,
                    payload.start_time_local,
                    payload.end_time_local,
                    payload.availability_type,
                    payload.rule_kind,
                    payload.allowed_category_id,
                    1 if payload.is_active else 0,
                    now_iso,
                    now_iso,
                ),
            )
            row = conn.execute("SELECT * FROM availability_rules WHERE id = ?;", (rule_id,)).fetchone()
            return _format_rule(row)

    def update_availability_rule(self, rule_id: str, payload: AvailabilityRuleUpdateRequest) -> dict[str, Any]:
        patch = payload.model_dump(exclude_none=True)
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            existing = conn.execute("SELECT * FROM availability_rules WHERE id = ?;", (rule_id,)).fetchone()
            if existing is None:
                raise NotFoundError(f"Availability rule '{rule_id}' not found.", code="rule_not_found")
            merged = dict(existing)
            if "is_active" in patch:
                patch["is_active"] = 1 if patch["is_active"] else 0
            merged.update(patch)
            try:
                validate_time_range_hhmm(merged["start_time_local"], merged["end_time_local"])
            except ValueError as exc:
                raise ValidationError(str(exc)) from exc
            ensure_foreign_refs_exist(conn, category_id=merged.get("allowed_category_id"))

            conn.execute(
                """
                UPDATE availability_rules
                SET title = ?, day_of_week = ?, start_time_local = ?, end_time_local = ?,
                    availability_type = ?, rule_kind = ?, allowed_category_id = ?, is_active = ?, updated_at = ?
                WHERE id = ?;
                """,
                (
                    merged["title"],
                    merged["day_of_week"],
                    merged["start_time_local"],
                    merged["end_time_local"],
                    merged["availability_type"],
                    merged["rule_kind"],
                    merged["allowed_category_id"],
                    merged["is_active"],
                    now_iso,
                    rule_id,
                ),
            )
            row = conn.execute("SELECT * FROM availability_rules WHERE id = ?;", (rule_id,)).fetchone()
            return _format_rule(row)

    def delete_availability_rule(self, rule_id: str) -> None:
        with self.db.transaction() as conn:
            found = conn.execute("SELECT id FROM availability_rules WHERE id = ?;", (rule_id,)).fetchone()
            if found is None:
                raise NotFoundError("Availability rule not found.", code="rule_not_found")
            conn.execute("DELETE FROM availability_rules WHERE id = ?;", (rule_id,))

    def create_availability_exception(self, payload: AvailabilityExceptionCreateRequest) -> dict[str, Any]:
        try:
            validate_time_range_hhmm(payload.start_time_local, payload.end_time_local)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

        exc_id = new_id()
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            ensure_foreign_refs_exist(conn, category_id=payload.allowed_category_id)
            conn.execute(
                """
                INSERT INTO availability_exceptions (
                    id, title, exception_date_local, start_time_local, end_time_local,
                    availability_type, allowed_category_id, reason, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    exc_id,
                    payload.title.strip(),
                    payload.exception_date_local,
                    payload.start_time_local,
                    payload.end_time_local,
                    payload.availability_type,
                    payload.allowed_category_id,
                    payload.reason.strip(),
                    now_iso,
                    now_iso,
                ),
            )
            row = conn.execute("SELECT * FROM availability_exceptions WHERE id = ?;", (exc_id,)).fetchone()
            return dict(row)

    def delete_availability_exception(self, exception_id: str) -> None:
        with self.db.transaction() as conn:
            found = conn.execute("SELECT id FROM availability_exceptions WHERE id = ?;", (exception_id,)).fetchone()
            if found is None:
                raise NotFoundError("Availability exception not found.", code="exception_not_found")
            conn.execute("DELETE FROM availability_exceptions WHERE id = ?;", (exception_id,))

    # --- Fixed / Calendar Events ---
    def list_events(self, start_utc: str | None = None, end_utc: str | None = None) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            cat_map = {r["id"]: dict(r) for r in conn.execute("SELECT id, name, color FROM categories;").fetchall()}
            if start_utc and end_utc:
                rows = conn.execute(
                    "SELECT * FROM events WHERE end_at_utc > ? AND start_at_utc < ? ORDER BY start_at_utc ASC;",
                    (format_utc_iso(parse_utc_iso(start_utc)), format_utc_iso(parse_utc_iso(end_utc))),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM events ORDER BY start_at_utc ASC;").fetchall()
            return [_format_event(r, cat_map) for r in rows]

    def create_event(self, payload: EventCreateRequest) -> dict[str, Any]:
        start_dt = parse_utc_iso(payload.start_at_utc)
        end_dt = parse_utc_iso(payload.end_at_utc)
        if end_dt < start_dt or (not payload.all_day and end_dt == start_dt):
            raise ValidationError("Event end time must be after start time.", code="invalid_time_window")

        ev_id = new_id()
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            ensure_foreign_refs_exist(conn, category_id=payload.category_id)
            conn.execute(
                """
                INSERT INTO events (
                    id, title, description, category_id, start_at_utc, end_at_utc,
                    all_day, is_fixed, location, recurrence_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '{}', ?, ?);
                """,
                (
                    ev_id,
                    payload.title.strip(),
                    payload.description.strip(),
                    payload.category_id,
                    format_utc_iso(start_dt),
                    format_utc_iso(end_dt),
                    1 if payload.all_day else 0,
                    1 if payload.is_fixed else 0,
                    payload.location.strip(),
                    now_iso,
                    now_iso,
                ),
            )
            cat_map = {r["id"]: dict(r) for r in conn.execute("SELECT id, name, color FROM categories;").fetchall()}
            row = conn.execute("SELECT * FROM events WHERE id = ?;", (ev_id,)).fetchone()
            return _format_event(row, cat_map)

    def update_event(self, event_id: str, payload: EventUpdateRequest) -> dict[str, Any]:
        patch = payload.model_dump(exclude_none=True)
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            existing = conn.execute("SELECT * FROM events WHERE id = ?;", (event_id,)).fetchone()
            if existing is None:
                raise NotFoundError("Event not found.", code="event_not_found")
            merged = dict(existing)
            if "start_at_utc" in patch:
                patch["start_at_utc"] = format_utc_iso(parse_utc_iso(patch["start_at_utc"]))
            if "end_at_utc" in patch:
                patch["end_at_utc"] = format_utc_iso(parse_utc_iso(patch["end_at_utc"]))
            if "all_day" in patch:
                patch["all_day"] = 1 if patch["all_day"] else 0
            if "is_fixed" in patch:
                patch["is_fixed"] = 1 if patch["is_fixed"] else 0
            merged.update(patch)
            if parse_utc_iso(merged["end_at_utc"]) < parse_utc_iso(merged["start_at_utc"]):
                raise ValidationError("Event end time must be after start time.")
            ensure_foreign_refs_exist(conn, category_id=merged.get("category_id"))

            conn.execute(
                """
                UPDATE events
                SET title = ?, description = ?, category_id = ?, start_at_utc = ?, end_at_utc = ?,
                    all_day = ?, is_fixed = ?, location = ?, updated_at = ?
                WHERE id = ?;
                """,
                (
                    merged["title"],
                    merged["description"],
                    merged["category_id"],
                    merged["start_at_utc"],
                    merged["end_at_utc"],
                    merged["all_day"],
                    merged["is_fixed"],
                    merged["location"],
                    now_iso,
                    event_id,
                ),
            )
            cat_map = {r["id"]: dict(r) for r in conn.execute("SELECT id, name, color FROM categories;").fetchall()}
            row = conn.execute("SELECT * FROM events WHERE id = ?;", (event_id,)).fetchone()
            return _format_event(row, cat_map)

    def delete_event(self, event_id: str) -> None:
        with self.db.transaction() as conn:
            found = conn.execute("SELECT id FROM events WHERE id = ?;", (event_id,)).fetchone()
            if found is None:
                raise NotFoundError("Event not found.", code="event_not_found")
            conn.execute("DELETE FROM events WHERE id = ?;", (event_id,))

    # --- Time Blocks & Conflict Checks ---
    def check_conflicts(self, payload: ConflictCheckRequest) -> list[dict[str, Any]]:
        start_dt = parse_utc_iso(payload.start_at_utc)
        end_dt = parse_utc_iso(payload.end_at_utc)
        with self.db.connection() as conn:
            cfg = self._get_user_calendar_settings(conn)
            rules, exceptions = self._load_availability_data(conn)
            occupied = self._load_occupied_intervals(conn)
            conflicts = detect_window_conflicts(
                start_utc=start_dt,
                end_utc=end_dt,
                category_id=payload.category_id,
                weekly_rules=rules,
                exceptions=exceptions,
                occupied=occupied,
                ignore_block_id=payload.ignore_block_id,
                tz_name=cfg["timezone"],
            )
            return [asdict(c) for c in conflicts]

    def list_time_blocks(
        self,
        *,
        start_utc: str | None = None,
        end_utc: str | None = None,
        task_id: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if start_utc and end_utc:
            clauses.append("end_at_utc > ? AND start_at_utc < ?")
            params.extend([format_utc_iso(parse_utc_iso(start_utc)), format_utc_iso(parse_utc_iso(end_utc))])
        if task_id:
            clauses.append("task_id = ?")
            params.append(task_id)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.db.connection() as conn:
            cat_map = {r["id"]: dict(r) for r in conn.execute("SELECT id, name, color FROM categories;").fetchall()}
            task_map = {r["id"]: dict(r) for r in conn.execute("SELECT id, title, status, priority, category_id FROM tasks;").fetchall()}
            rows = conn.execute(
                f"SELECT * FROM time_blocks {where_sql} ORDER BY start_at_utc ASC;",
                params,
            ).fetchall()
            return [_format_time_block(r, cat_map, task_map) for r in rows]

    def _assert_task_dependencies_ready(self, conn, task_id: str | None) -> None:
        if not task_id:
            return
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
                "Cannot schedule task until prerequisite tasks are completed.",
                code="dependency_not_completed",
                details={"blocking_task_ids": [b["id"] for b in blocking]},
            )

    def _validate_and_raise_conflicts(
        self,
        conn,
        *,
        start_dt: datetime,
        end_dt: datetime,
        category_id: str | None,
        ignore_block_id: str | None = None,
        allow_overlap_override: bool = False,
        tz_name: str,
    ) -> None:
        rules, exceptions = self._load_availability_data(conn)
        occupied = self._load_occupied_intervals(conn)
        conflicts = detect_window_conflicts(
            start_utc=start_dt,
            end_utc=end_dt,
            category_id=category_id,
            weekly_rules=rules,
            exceptions=exceptions,
            occupied=occupied,
            ignore_block_id=ignore_block_id,
            tz_name=tz_name,
        )
        # Never bypass Busy availability or Reserved category constraints unless user edits availability
        blocking = [
            c
            for c in conflicts
            if not allow_overlap_override or c.conflict_type in ("busy_availability", "reserved_mismatch")
        ]
        if blocking:
            raise ConflictError(
                blocking[0].message,
                code="schedule_conflict",
                details={"conflicts": [asdict(c) for c in blocking]},
            )

    def create_time_block(self, payload: TimeBlockCreateRequest) -> dict[str, Any]:
        start_dt = parse_utc_iso(payload.start_at_utc)
        end_dt = parse_utc_iso(payload.end_at_utc)
        if end_dt <= start_dt:
            raise ValidationError("Time block end_at_utc must be after start_at_utc.", code="invalid_time_window")

        start_iso = format_utc_iso(start_dt)
        end_iso = format_utc_iso(end_dt)
        block_id = new_id()
        now_iso = utc_now_iso()

        with self.db.transaction() as conn:
            cfg = self._get_user_calendar_settings(conn)
            title = (payload.title or "").strip()
            category_id = payload.category_id

            if payload.task_id:
                task = conn.execute("SELECT * FROM tasks WHERE id = ?;", (payload.task_id,)).fetchone()
                if task is None:
                    raise NotFoundError(f"Task '{payload.task_id}' not found.", code="task_not_found")
                self._assert_task_dependencies_ready(conn, payload.task_id)
                if not title:
                    title = task["title"]
                if category_id is None:
                    category_id = task["category_id"]

            if not title:
                raise ValidationError("Time block title is required when no task_id is supplied.")

            ensure_foreign_refs_exist(conn, category_id=category_id)
            self._validate_and_raise_conflicts(
                conn,
                start_dt=start_dt,
                end_dt=end_dt,
                category_id=category_id,
                allow_overlap_override=payload.allow_overlap_override,
                tz_name=cfg["timezone"],
            )

            conn.execute(
                """
                INSERT INTO time_blocks (
                    id, task_id, event_id, title, category_id, start_at_utc, end_at_utc,
                    block_source, is_locked, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    block_id,
                    payload.task_id,
                    payload.event_id,
                    title,
                    category_id,
                    start_iso,
                    end_iso,
                    payload.block_source,
                    1 if payload.is_locked else 0,
                    now_iso,
                    now_iso,
                ),
            )

            if payload.task_id:
                conn.execute(
                    "UPDATE tasks SET planned_start_utc = ?, planned_end_utc = ?, updated_at = ? WHERE id = ?;",
                    (start_iso, end_iso, now_iso, payload.task_id),
                )

            cat_map = {r["id"]: dict(r) for r in conn.execute("SELECT id, name, color FROM categories;").fetchall()}
            task_map = {r["id"]: dict(r) for r in conn.execute("SELECT id, title, status, priority, category_id FROM tasks;").fetchall()}
            row = conn.execute("SELECT * FROM time_blocks WHERE id = ?;", (block_id,)).fetchone()
            return _format_time_block(row, cat_map, task_map)

    def update_time_block(self, block_id: str, payload: TimeBlockUpdateRequest) -> dict[str, Any]:
        patch = payload.model_dump(exclude_unset=True)
        allow_override = bool(patch.pop("allow_overlap_override", False))
        now_iso = utc_now_iso()

        with self.db.transaction() as conn:
            cfg = self._get_user_calendar_settings(conn)
            existing = conn.execute("SELECT * FROM time_blocks WHERE id = ?;", (block_id,)).fetchone()
            if existing is None:
                raise NotFoundError("Time block not found.", code="time_block_not_found")

            merged = dict(existing)
            if "start_at_utc" in patch and patch["start_at_utc"] is not None:
                patch["start_at_utc"] = format_utc_iso(parse_utc_iso(patch["start_at_utc"]))
            if "end_at_utc" in patch and patch["end_at_utc"] is not None:
                patch["end_at_utc"] = format_utc_iso(parse_utc_iso(patch["end_at_utc"]))
            if "is_locked" in patch and patch["is_locked"] is not None:
                patch["is_locked"] = 1 if patch["is_locked"] else 0
            merged.update(patch)

            start_dt = parse_utc_iso(merged["start_at_utc"])
            end_dt = parse_utc_iso(merged["end_at_utc"])
            if end_dt <= start_dt:
                raise ValidationError("Time block end_at_utc must be after start_at_utc.", code="invalid_time_window")

            ensure_foreign_refs_exist(conn, category_id=merged.get("category_id"))
            if merged["task_id"]:
                self._assert_task_dependencies_ready(conn, merged["task_id"])

            self._validate_and_raise_conflicts(
                conn,
                start_dt=start_dt,
                end_dt=end_dt,
                category_id=merged.get("category_id"),
                ignore_block_id=block_id,
                allow_overlap_override=allow_override,
                tz_name=cfg["timezone"],
            )

            conn.execute(
                """
                UPDATE time_blocks
                SET title = ?, category_id = ?, start_at_utc = ?, end_at_utc = ?, is_locked = ?, updated_at = ?
                WHERE id = ?;
                """,
                (
                    merged["title"],
                    merged["category_id"],
                    merged["start_at_utc"],
                    merged["end_at_utc"],
                    merged["is_locked"],
                    now_iso,
                    block_id,
                ),
            )
            if merged["task_id"]:
                conn.execute(
                    "UPDATE tasks SET planned_start_utc = ?, planned_end_utc = ?, updated_at = ? WHERE id = ?;",
                    (merged["start_at_utc"], merged["end_at_utc"], now_iso, merged["task_id"]),
                )

            cat_map = {r["id"]: dict(r) for r in conn.execute("SELECT id, name, color FROM categories;").fetchall()}
            task_map = {r["id"]: dict(r) for r in conn.execute("SELECT id, title, status, priority, category_id FROM tasks;").fetchall()}
            row = conn.execute("SELECT * FROM time_blocks WHERE id = ?;", (block_id,)).fetchone()
            return _format_time_block(row, cat_map, task_map)

    def delete_time_block(self, block_id: str) -> None:
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            existing = conn.execute("SELECT * FROM time_blocks WHERE id = ?;", (block_id,)).fetchone()
            if existing is None:
                raise NotFoundError("Time block not found.", code="time_block_not_found")
            task_id = existing["task_id"]
            conn.execute("DELETE FROM time_blocks WHERE id = ?;", (block_id,))
            if task_id:
                remaining = conn.execute(
                    "SELECT start_at_utc, end_at_utc FROM time_blocks WHERE task_id = ? ORDER BY start_at_utc ASC LIMIT 1;",
                    (task_id,),
                ).fetchone()
                if remaining:
                    conn.execute(
                        "UPDATE tasks SET planned_start_utc = ?, planned_end_utc = ?, updated_at = ? WHERE id = ?;",
                        (remaining["start_at_utc"], remaining["end_at_utc"], now_iso, task_id),
                    )
                else:
                    conn.execute(
                        "UPDATE tasks SET planned_start_utc = NULL, planned_end_utc = NULL, updated_at = ? WHERE id = ?;",
                        (now_iso, task_id),
                    )

    # --- Deterministic Scheduling Proposals & Confirmation-Gated Apply ---
    def _build_candidates(self, conn, rows) -> list[TaskCandidate]:
        goal_weights = {
            r["id"]: int(r["importance_weight"])
            for r in conn.execute("SELECT id, importance_weight FROM goals WHERE status = 'active';").fetchall()
        }
        blocked_task_ids = {
            r["task_id"]
            for r in conn.execute(
                """
                SELECT DISTINCT td.task_id
                FROM task_dependencies td
                JOIN tasks req ON req.id = td.depends_on_task_id
                WHERE req.status != 'completed';
                """
            ).fetchall()
        }
        return [
            TaskCandidate(
                id=r["id"],
                title=r["title"],
                category_id=r["category_id"],
                priority=r["priority"],
                deadline_utc=r["deadline_utc"],
                estimated_minutes=r["estimated_minutes"],
                energy_level=r["energy_level"],
                has_incomplete_dependencies=(r["id"] in blocked_task_ids),
                goal_importance_weight=goal_weights.get(r["goal_id"], 0) if r["goal_id"] else 0,
                planned_start_utc=r["planned_start_utc"],
                planned_end_utc=r["planned_end_utc"],
            )
            for r in rows
        ]

    def suggest_schedule(self, payload: ScheduleSuggestRequest) -> dict[str, Any]:
        with self.db.connection() as conn:
            cfg = self._get_user_calendar_settings(conn)
            horizon_start = (
                parse_utc_iso(payload.horizon_start_utc) if payload.horizon_start_utc else utc_now()
            )
            energy = payload.daily_energy or cfg["daily_energy"]

            if payload.task_ids:
                placeholders = ",".join("?" for _ in payload.task_ids)
                rows = conn.execute(
                    f"SELECT * FROM tasks WHERE id IN ({placeholders}) AND status != 'completed' AND is_archived = 0;",
                    payload.task_ids,
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM tasks
                    WHERE is_archived = 0 AND status != 'completed'
                      AND planned_start_utc IS NULL
                      AND NOT EXISTS (SELECT 1 FROM time_blocks tb WHERE tb.task_id = tasks.id);
                    """
                ).fetchall()

            candidates = self._build_candidates(conn, rows)
            rules, exceptions = self._load_availability_data(conn)
            occupied = self._load_occupied_intervals(conn)

            plan = propose_schedule(
                candidates=candidates,
                weekly_rules=rules,
                exceptions=exceptions,
                occupied=occupied,
                horizon_start_utc=horizon_start,
                horizon_days=payload.horizon_days,
                daily_energy=energy,
                tz_name=cfg["timezone"],
                is_reschedule=False,
            )
            return {
                "requires_confirmation": True,
                "daily_energy": energy,
                "proposals": [asdict(p) for p in plan.proposals],
                "skipped": [asdict(s) for s in plan.skipped],
            }

    def suggest_reschedule_missed(self, payload: RescheduleMissedRequest) -> dict[str, Any]:
        now = utc_now()
        now_iso = format_utc_iso(now)
        with self.db.connection() as conn:
            cfg = self._get_user_calendar_settings(conn)
            energy = payload.daily_energy or cfg["daily_energy"]
            rows = conn.execute(
                """
                SELECT * FROM tasks
                WHERE is_archived = 0
                  AND status != 'completed'
                  AND planned_end_utc IS NOT NULL
                  AND planned_end_utc < ?;
                """,
                (now_iso,),
            ).fetchall()

            candidates = self._build_candidates(conn, rows)
            rules, exceptions = self._load_availability_data(conn)
            occupied = self._load_occupied_intervals(conn)

            plan = propose_schedule(
                candidates=candidates,
                weekly_rules=rules,
                exceptions=exceptions,
                occupied=occupied,
                horizon_start_utc=now,
                horizon_days=payload.horizon_days,
                daily_energy=energy,
                tz_name=cfg["timezone"],
                is_reschedule=True,
            )
            return {
                "requires_confirmation": True,
                "missed_count": len(rows),
                "daily_energy": energy,
                "proposals": [asdict(p) for p in plan.proposals],
                "skipped": [asdict(s) for s in plan.skipped],
            }

    def apply_schedule_proposals(self, payload: ScheduleApplyRequest) -> list[dict[str, Any]]:
        """Persist ONLY user-confirmed schedule/reschedule proposals atomically."""
        now_iso = utc_now_iso()
        applied_blocks: list[dict[str, Any]] = []

        with self.db.transaction() as conn:
            cfg = self._get_user_calendar_settings(conn)
            for item in payload.proposals:
                start_dt = parse_utc_iso(item.start_at_utc)
                end_dt = parse_utc_iso(item.end_at_utc)
                if end_dt <= start_dt:
                    raise ValidationError("Proposal end_at_utc must be after start_at_utc.")

                task = conn.execute("SELECT * FROM tasks WHERE id = ?;", (item.task_id,)).fetchone()
                if task is None:
                    raise NotFoundError(f"Task '{item.task_id}' not found.", code="task_not_found")
                self._assert_task_dependencies_ready(conn, item.task_id)

                category_id = item.category_id if item.category_id is not None else task["category_id"]
                title = (item.title or task["title"]).strip()
                start_iso = format_utc_iso(start_dt)
                end_iso = format_utc_iso(end_dt)

                # Replace any existing uncompleted/missed unlocked blocks for this task
                old_blocks = conn.execute(
                    "SELECT id FROM time_blocks WHERE task_id = ? AND is_locked = 0;",
                    (item.task_id,),
                ).fetchall()
                for ob in old_blocks:
                    conn.execute("DELETE FROM time_blocks WHERE id = ?;", (ob["id"],))

                self._validate_and_raise_conflicts(
                    conn,
                    start_dt=start_dt,
                    end_dt=end_dt,
                    category_id=category_id,
                    tz_name=cfg["timezone"],
                )

                block_id = new_id()
                conn.execute(
                    """
                    INSERT INTO time_blocks (
                        id, task_id, event_id, title, category_id, start_at_utc, end_at_utc,
                        block_source, is_locked, created_at, updated_at
                    ) VALUES (?, ?, NULL, ?, ?, ?, ?, ?, 0, ?, ?);
                    """,
                    (
                        block_id,
                        item.task_id,
                        title,
                        category_id,
                        start_iso,
                        end_iso,
                        payload.source,
                        now_iso,
                        now_iso,
                    ),
                )
                record_task_history(
                    conn,
                    task_id=item.task_id,
                    field_name="planned_start_utc",
                    old_value=task["planned_start_utc"],
                    new_value=start_iso,
                    change_source=payload.source,
                )
                record_task_history(
                    conn,
                    task_id=item.task_id,
                    field_name="planned_end_utc",
                    old_value=task["planned_end_utc"],
                    new_value=end_iso,
                    change_source=payload.source,
                )
                conn.execute(
                    "UPDATE tasks SET planned_start_utc = ?, planned_end_utc = ?, updated_at = ? WHERE id = ?;",
                    (start_iso, end_iso, now_iso, item.task_id),
                )
                applied_blocks.append({"id": block_id, "task_id": item.task_id, "start_at_utc": start_iso, "end_at_utc": end_iso})

        return applied_blocks
