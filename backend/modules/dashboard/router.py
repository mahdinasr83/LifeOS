"""Dashboard schemas, service, and router for /api/dashboard (PRD Section 5)."""

from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field, field_validator

from backend.core.database import DatabaseManager, utc_now, utc_now_iso
from backend.core.exceptions import ValidationError
from backend.core.jalali import dual_date_info
from backend.core.timezone import (
    DEFAULT_TIMEZONE,
    format_utc_iso,
    now_in_timezone,
    parse_utc_iso,
    resolve_timezone,
)
from backend.modules.auth.dependencies import require_active_session
from backend.modules.auth.service import AuthenticatedSession
from backend.modules.calendar.schemas import EventCreateRequest
from backend.modules.calendar.service import CalendarService
from backend.modules.habits.service import HabitService
from backend.modules.inbox.router import InboxCreateRequest, InboxService
from backend.modules.tasks.schemas import TaskCreateRequest
from backend.modules.tasks.service import TaskService

VALID_WIDGET_IDS: tuple[str, ...] = (
    "day_summary",
    "quick_add",
    "today_tasks",
    "today_schedule",
    "overdue_tasks",
    "active_goals",
    "active_projects",
    "daily_habits",
    "upcoming_events",
    "ai_suggestions",
)


class DashboardWidgetItem(BaseModel):
    id: str
    visible: bool = True
    order: int = Field(ge=1, le=20)

    @field_validator("id")
    @classmethod
    def check_id(cls, value: str) -> str:
        if value not in VALID_WIDGET_IDS:
            raise ValueError(f"Unknown dashboard widget '{value}'.")
        return value


class DashboardWidgetsUpdateRequest(BaseModel):
    widgets: list[DashboardWidgetItem]

    @field_validator("widgets")
    @classmethod
    def validate_all_present(cls, items: list[DashboardWidgetItem]) -> list[DashboardWidgetItem]:
        ids = [i.id for i in items]
        if len(ids) != len(set(ids)) or set(ids) != set(VALID_WIDGET_IDS):
            raise ValueError("widgets must contain all 10 dashboard widget IDs exactly once.")
        return [
            DashboardWidgetItem(id=item.id, visible=item.visible, order=idx)
            for idx, item in enumerate(sorted(items, key=lambda x: x.order), start=1)
        ]


class QuickAddRequest(BaseModel):
    kind: Literal["task", "note", "event"]
    title: str = Field(min_length=1, max_length=240)
    description: str = Field(default="", max_length=2000)
    category_id: str | None = None
    priority: Literal["low", "medium", "high", "urgent"] = "medium"
    deadline_utc: str | None = None
    start_at_utc: str | None = None
    end_at_utc: str | None = None


def default_dashboard_widgets() -> list[dict[str, Any]]:
    return [{"id": wid, "visible": True, "order": idx} for idx, wid in enumerate(VALID_WIDGET_IDS, start=1)]


class DashboardService:
    """Aggregates daily operational data across Tasks, Calendar, Goals, Projects, Habits, and AI."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def get_widget_config(self) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            row = conn.execute("SELECT value_json FROM settings WHERE key = 'dashboard.widgets';").fetchone()
        if not row:
            return default_dashboard_widgets()
        try:
            items = json.loads(row["value_json"])
            validated = DashboardWidgetsUpdateRequest(widgets=items)
            return [w.model_dump() for w in validated.widgets]
        except Exception:
            return default_dashboard_widgets()

    def update_widget_config(self, payload: DashboardWidgetsUpdateRequest) -> list[dict[str, Any]]:
        serialized = [w.model_dump() for w in payload.widgets]
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value_json, section, updated_at)
                VALUES ('dashboard.widgets', ?, 'appearance', ?)
                ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at;
                """,
                (json.dumps(serialized), utc_now_iso()),
            )
        return serialized

    def get_summary(self, *, date_str: str | None = None) -> dict[str, Any]:
        with self.db.connection() as conn:
            tz_row = conn.execute("SELECT value_json FROM settings WHERE key = 'general.timezone';").fetchone()
            tz_name = json.loads(tz_row["value_json"]) if tz_row else DEFAULT_TIMEZONE
            tz = resolve_timezone(tz_name)

            if date_str:
                try:
                    target_date = date.fromisoformat(date_str.strip())
                except ValueError as exc:
                    raise ValidationError("date must be YYYY-MM-DD.") from exc
            else:
                target_date = now_in_timezone(tz_name).date()

            day_start_local = datetime.combine(target_date, time(0, 0), tzinfo=tz)
            day_end_local = day_start_local + timedelta(days=1)
            day_start_utc = format_utc_iso(day_start_local)
            day_end_utc = format_utc_iso(day_end_local)
            week_end_utc = format_utc_iso(day_start_local + timedelta(days=7))
            now_dt = utc_now()
            now_iso = format_utc_iso(now_dt)

            cat_map = {r["id"]: dict(r) for r in conn.execute("SELECT id, name, color FROM categories;").fetchall()}

            # Tasks due or planned on target_date
            today_task_rows = conn.execute(
                """
                SELECT * FROM tasks
                WHERE is_archived = 0
                  AND (
                    (deadline_utc >= ? AND deadline_utc < ?)
                    OR (planned_start_utc >= ? AND planned_start_utc < ?)
                  )
                ORDER BY
                  CASE status WHEN 'in_progress' THEN 0 WHEN 'pending' THEN 1 ELSE 2 END,
                  CASE priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END;
                """,
                (day_start_utc, day_end_utc, day_start_utc, day_end_utc),
            ).fetchall()

            overdue_rows = conn.execute(
                """
                SELECT * FROM tasks
                WHERE is_archived = 0 AND status != 'completed'
                  AND deadline_utc IS NOT NULL AND deadline_utc < ?
                ORDER BY deadline_utc ASC;
                """,
                (now_iso,),
            ).fetchall()

            blocks = conn.execute(
                """
                SELECT * FROM time_blocks
                WHERE end_at_utc > ? AND start_at_utc < ?
                ORDER BY start_at_utc ASC;
                """,
                (day_start_utc, day_end_utc),
            ).fetchall()

            today_events = conn.execute(
                """
                SELECT * FROM events
                WHERE end_at_utc > ? AND start_at_utc < ?
                ORDER BY start_at_utc ASC;
                """,
                (day_start_utc, day_end_utc),
            ).fetchall()

            upcoming_events = conn.execute(
                """
                SELECT * FROM events
                WHERE start_at_utc >= ? AND start_at_utc < ?
                ORDER BY start_at_utc ASC
                LIMIT 10;
                """,
                (now_iso, week_end_utc),
            ).fetchall()

            active_goals = conn.execute(
                """
                SELECT id, title, horizon, computed_progress, deadline_utc, importance_weight
                FROM goals
                WHERE status = 'active'
                ORDER BY importance_weight DESC, created_at DESC
                LIMIT 8;
                """
            ).fetchall()

            active_projects = conn.execute(
                """
                SELECT id, name, mode, status, priority, progress, end_date_utc
                FROM projects
                WHERE status IN ('planning', 'active')
                ORDER BY created_at DESC
                LIMIT 8;
                """
            ).fetchall()

            running_timer_row = conn.execute(
                """
                SELECT l.*, t.title AS task_title
                FROM task_time_logs l
                JOIN tasks t ON t.id = l.task_id
                WHERE l.ended_at_utc IS NULL
                ORDER BY l.started_at_utc DESC
                LIMIT 1;
                """
            ).fetchone()

            logged_today_sec = conn.execute(
                """
                SELECT COALESCE(SUM(duration_seconds), 0) AS total_sec
                FROM task_time_logs
                WHERE started_at_utc >= ? AND started_at_utc < ?;
                """,
                (day_start_utc, day_end_utc),
            ).fetchone()["total_sec"]

            pending_ai = conn.execute(
                """
                SELECT id, suggestion_type, title, rationale, status, created_at
                FROM ai_suggestions
                WHERE status = 'pending'
                ORDER BY created_at DESC
                LIMIT 5;
                """
            ).fetchall()

            # Build today's timeline
            timeline: list[dict[str, Any]] = []
            for ev in today_events:
                cat = cat_map.get(ev["category_id"]) if ev["category_id"] else None
                timeline.append(
                    {
                        "kind": "event",
                        "id": ev["id"],
                        "title": ev["title"],
                        "start_at_utc": ev["start_at_utc"],
                        "end_at_utc": ev["end_at_utc"],
                        "category_color": cat["color"] if cat else None,
                    }
                )
            for blk in blocks:
                cat = cat_map.get(blk["category_id"]) if blk["category_id"] else None
                timeline.append(
                    {
                        "kind": "time_block",
                        "id": blk["id"],
                        "task_id": blk["task_id"],
                        "title": blk["title"],
                        "start_at_utc": blk["start_at_utc"],
                        "end_at_utc": blk["end_at_utc"],
                        "category_color": cat["color"] if cat else None,
                    }
                )
            timeline.sort(key=lambda x: x["start_at_utc"])

            today_tasks = [
                {
                    "id": t["id"],
                    "title": t["title"],
                    "status": t["status"],
                    "priority": t["priority"],
                    "category_id": t["category_id"],
                    "category_color": cat_map[t["category_id"]]["color"] if t["category_id"] in cat_map else None,
                    "deadline_utc": t["deadline_utc"],
                    "planned_start_utc": t["planned_start_utc"],
                    "actual_minutes": t["actual_minutes"],
                    "is_overdue": bool(
                        t["deadline_utc"] and t["status"] != "completed" and parse_utc_iso(t["deadline_utc"]) < now_dt
                    ),
                }
                for t in today_task_rows
            ]
            done_today = sum(1 for t in today_tasks if t["status"] == "completed")

            overdue_tasks = [
                {
                    "id": t["id"],
                    "title": t["title"],
                    "priority": t["priority"],
                    "deadline_utc": t["deadline_utc"],
                    "category_color": cat_map[t["category_id"]]["color"] if t["category_id"] in cat_map else None,
                }
                for t in overdue_rows
            ]

            habits = HabitService(self.db).list_habits(active_only=True)
            daily_habits = []
            for h in habits:
                log_row = conn.execute(
                    "SELECT completed, value FROM habit_logs WHERE habit_id = ? AND log_date_local = ?;",
                    (h["id"], target_date.isoformat()),
                ).fetchone()
                daily_habits.append(
                    {
                        "id": h["id"],
                        "title": h["title"],
                        "habit_type": h["habit_type"],
                        "unit": h["unit"],
                        "target_value": h["target_value"],
                        "current_streak": h["metrics"]["current_streak"],
                        "completed_on_date": bool(log_row and log_row["completed"]),
                        "value_on_date": float(log_row["value"]) if log_row else 0.0,
                    }
                )

            ach_rows = conn.execute("SELECT points FROM achievements WHERE unlocked_at IS NOT NULL;").fetchall()
            total_points = sum(int(a["points"]) for a in ach_rows)

        date_info = dual_date_info(
            now_in_timezone(tz_name) if target_date == now_in_timezone(tz_name).date() else target_date,
            tz_name,
        )
        return {
            "target_date_local": target_date.isoformat(),
            "date_info": date_info,
            "day_summary": {
                "today_tasks_total": len(today_tasks),
                "today_tasks_completed": done_today,
                "today_completion_pct": round((done_today / len(today_tasks)) * 100.0, 1) if today_tasks else 0.0,
                "overdue_count": len(overdue_tasks),
                "habits_total": len(daily_habits),
                "habits_completed": sum(1 for h in daily_habits if h["completed_on_date"]),
                "logged_minutes_today": int(round(int(logged_today_sec) / 60)),
            },
            "active_timer": dict(running_timer_row) if running_timer_row else None,
            "today_tasks": today_tasks,
            "today_schedule": timeline,
            "overdue_tasks": overdue_tasks,
            "active_goals": [dict(g) for g in active_goals],
            "active_projects": [dict(p) for p in active_projects],
            "daily_habits": daily_habits,
            "upcoming_events": [dict(e) for e in upcoming_events],
            "ai_suggestions": [dict(s) for s in pending_ai],
            "motivation": {
                "points": total_points,
                "level": 1 + (total_points // 100),
                "unlocked_badges": len(ach_rows),
            },
            "widgets": self.get_widget_config(),
        }

    def quick_add(self, payload: QuickAddRequest) -> dict[str, Any]:
        if payload.kind == "task":
            created = TaskService(self.db).create_task(
                TaskCreateRequest(
                    title=payload.title,
                    description=payload.description,
                    category_id=payload.category_id,
                    priority=payload.priority,
                    deadline_utc=payload.deadline_utc,
                )
            )
            return {"kind": "task", "item": created}

        if payload.kind == "note":
            created = InboxService(self.db).create_item(
                InboxCreateRequest(title=payload.title, content=payload.description, item_type="note")
            )
            return {"kind": "note", "item": created}

        # Event
        if not payload.start_at_utc or not payload.end_at_utc:
            raise ValidationError("Creating an event via Quick Add requires start_at_utc and end_at_utc.")
        created = CalendarService(self.db).create_event(
            EventCreateRequest(
                title=payload.title,
                description=payload.description,
                category_id=payload.category_id,
                start_at_utc=payload.start_at_utc,
                end_at_utc=payload.end_at_utc,
            )
        )
        return {"kind": "event", "item": created}


router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


def _get_service(request: Request) -> DashboardService:
    return DashboardService(request.app.state.db)


@router.get("/summary")
def get_dashboard_summary(
    request: Request,
    date: str | None = Query(default=None, description="Local target date YYYY-MM-DD"),
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).get_summary(date_str=date)


@router.put("/widgets")
def update_dashboard_widgets(
    payload: DashboardWidgetsUpdateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).update_widget_config(payload)


@router.post("/quick-add", status_code=201)
def dashboard_quick_add(
    payload: QuickAddRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).quick_add(payload)
