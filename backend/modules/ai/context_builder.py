"""Privacy-preserving minimal context builder for AI requests."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

from backend.core.jalali import dual_date_info
from backend.core.timezone import (
    DEFAULT_TIMEZONE,
    format_utc_iso,
    now_in_timezone,
    resolve_timezone,
)
from backend.modules.ai.providers import estimate_tokens
from backend.modules.ai.schemas import AIDataScopes


@dataclass(frozen=True)
class BuiltContext:
    payload: dict[str, Any]
    allowed_categories: list[str]
    scopes_used: list[str]
    estimated_input_tokens: int


def _category_allowed(category_id: str | None, allowed_categories: list[str]) -> bool:
    if not allowed_categories:
        return False
    if category_id is None:
        return True
    return category_id in allowed_categories


def build_ai_context(
    conn: sqlite3.Connection,
    *,
    action_type: str,
    allowed_categories: list[str],
    scopes: AIDataScopes,
    task_id: str | None = None,
    target_date_local: str | None = None,
) -> BuiltContext:
    """Assemble only the minimal relevant DB slice respecting category & scope privacy controls."""
    settings_rows = conn.execute(
        "SELECT key, value_json FROM settings WHERE key IN ('general.language', 'general.timezone', 'general.calendar', 'schedule.daily_energy_default');"
    ).fetchall()
    settings_map = {r["key"]: json.loads(r["value_json"]) for r in settings_rows}
    tz_name = settings_map.get("general.timezone", DEFAULT_TIMEZONE)
    language = settings_map.get("general.language", "fa")
    calendar_mode = settings_map.get("general.calendar", "jalali")

    local_now = now_in_timezone(tz_name)
    local_today = local_now.date()
    target_date = date.fromisoformat(target_date_local) if target_date_local else local_today
    tz = resolve_timezone(tz_name)
    day_start_utc = format_utc_iso(datetime.combine(target_date, time.min, tzinfo=tz))
    day_end_utc = format_utc_iso(datetime.combine(target_date + timedelta(days=1), time.min, tzinfo=tz))

    # User AI personal profile
    prof_row = conn.execute(
        "SELECT * FROM ai_profiles WHERE id = 'default_ai_profile';"
    ).fetchone()
    profile_ctx: dict[str, Any] = {}
    if prof_row is not None:
        profile_ctx = {
            "long_term_goals_summary": prof_row["long_term_goals_summary"],
            "time_constraints_summary": prof_row["time_constraints_summary"],
            "scheduling_preferences": json.loads(prof_row["scheduling_preferences_json"] or "{}"),
            "personal_priorities": json.loads(prof_row["personal_priorities_json"] or "{}"),
        }

    # Available allowed categories lookup
    cat_rows = conn.execute(
        "SELECT id, name, name_en FROM categories ORDER BY sort_order ASC;"
    ).fetchall()
    allowed_cat_rows = [
        {"id": r["id"], "name": r["name"], "name_en": r["name_en"]}
        for r in cat_rows
        if r["id"] in allowed_categories
    ]

    payload: dict[str, Any] = {
        "action_type": action_type,
        "language": language,
        "timezone": tz_name,
        "calendar_mode": calendar_mode,
        "target_date": dual_date_info(target_date, tz_name),
        "daily_energy": settings_map.get("schedule.daily_energy_default", "medium"),
        "allowed_categories": allowed_cat_rows,
        "profile": profile_ctx,
    }
    scopes_used: list[str] = ["profile"]

    if action_type == "nl_parse":
        # Minimal context for NL parsing: only today's date + allowed category labels
        est = estimate_tokens(json.dumps(payload, ensure_ascii=False))
        return BuiltContext(payload, list(allowed_categories), scopes_used, est)

    if action_type == "inbox_triage":
        inbox_rows = conn.execute(
            """
            SELECT id, title, content, item_type, created_at
            FROM inbox_items
            WHERE status = 'unprocessed'
            ORDER BY created_at DESC
            LIMIT 25;
            """
        ).fetchall()
        payload["unprocessed_inbox"] = [dict(r) for r in inbox_rows]
        scopes_used.append("inbox")
        est = estimate_tokens(json.dumps(payload, ensure_ascii=False))
        return BuiltContext(payload, list(allowed_categories), scopes_used, est)

    if action_type == "task_breakdown" and task_id:
        t_row = conn.execute(
            "SELECT id, title, description, category_id, priority, estimated_minutes, deadline_utc FROM tasks WHERE id = ?;",
            (task_id,),
        ).fetchone()
        if t_row is not None and _category_allowed(t_row["category_id"], allowed_categories):
            subs = conn.execute(
                "SELECT id, title, is_completed FROM subtasks WHERE task_id = ? ORDER BY sort_order ASC;",
                (task_id,),
            ).fetchall()
            payload["target_task"] = dict(t_row)
            payload["existing_subtasks"] = [dict(s) for s in subs]
            scopes_used.append("tasks")
        est = estimate_tokens(json.dumps(payload, ensure_ascii=False))
        return BuiltContext(payload, list(allowed_categories), scopes_used, est)

    # Tasks slice (relevant active/overdue/today tasks)
    if scopes.include_tasks and action_type in {
        "chat",
        "daily_plan",
        "weekly_plan",
        "reschedule_missed",
        "detect_unrealistic",
        "report",
    }:
        t_rows = conn.execute(
            """
            SELECT id, title, category_id, status, priority,
                   planned_start_utc, planned_end_utc, deadline_utc,
                   estimated_minutes, actual_minutes
            FROM tasks
            WHERE status != 'completed'
            ORDER BY CASE priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END ASC,
                     created_at DESC
            LIMIT 40;
            """
        ).fetchall()
        payload["active_tasks"] = [
            dict(r) for r in t_rows if _category_allowed(r["category_id"], allowed_categories)
        ]
        scopes_used.append("tasks")

    # Calendar / availability slice
    if scopes.include_calendar and action_type in {
        "chat",
        "daily_plan",
        "weekly_plan",
        "reschedule_missed",
        "detect_unrealistic",
    }:
        week_end_utc = format_utc_iso(datetime.combine(target_date + timedelta(days=7), time.min, tzinfo=tz))
        ev_rows = conn.execute(
            """
            SELECT id, title, category_id, start_at_utc, end_at_utc, is_fixed
            FROM events
            WHERE end_at_utc > ? AND start_at_utc < ?
            ORDER BY start_at_utc ASC
            LIMIT 25;
            """,
            (day_start_utc, week_end_utc),
        ).fetchall()
        blk_rows = conn.execute(
            """
            SELECT id, task_id, title, category_id, start_at_utc, end_at_utc, block_source
            FROM time_blocks
            WHERE end_at_utc > ? AND start_at_utc < ?
            ORDER BY start_at_utc ASC
            LIMIT 30;
            """,
            (day_start_utc, week_end_utc),
        ).fetchall()
        avail_rows = conn.execute(
            """
            SELECT day_of_week, start_time_local, end_time_local, availability_type, allowed_category_id
            FROM availability_rules
            WHERE is_active = 1;
            """
        ).fetchall()
        payload["upcoming_events"] = [
            dict(r) for r in ev_rows if _category_allowed(r["category_id"], allowed_categories)
        ]
        payload["time_blocks"] = [
            dict(r) for r in blk_rows if _category_allowed(r["category_id"], allowed_categories)
        ]
        payload["availability_rules"] = [dict(r) for r in avail_rows]
        scopes_used.append("calendar")

    # Goals slice
    if scopes.include_goals and action_type in {
        "chat",
        "weekly_plan",
        "goals_analysis",
        "report",
    }:
        g_rows = conn.execute(
            """
            SELECT id, title, horizon, category_id, status, deadline_utc, computed_progress, importance_weight
            FROM goals
            WHERE status != 'archived'
            ORDER BY importance_weight DESC, created_at DESC
            LIMIT 20;
            """
        ).fetchall()
        payload["goals"] = [
            dict(r) for r in g_rows if _category_allowed(r["category_id"], allowed_categories)
        ]
        scopes_used.append("goals")

    # Projects slice
    if scopes.include_projects and action_type in {
        "chat",
        "weekly_plan",
        "projects_analysis",
        "report",
    }:
        p_rows = conn.execute(
            """
            SELECT id, name, category_id, mode, status, priority, end_date_utc, progress
            FROM projects
            WHERE status != 'archived'
            ORDER BY created_at DESC
            LIMIT 20;
            """
        ).fetchall()
        payload["projects"] = [
            dict(r) for r in p_rows if _category_allowed(r["category_id"], allowed_categories)
        ]
        scopes_used.append("projects")

    # Habits slice
    if scopes.include_habits and action_type in {
        "chat",
        "daily_plan",
        "weekly_plan",
        "habits_analysis",
        "report",
    }:
        h_rows = conn.execute(
            """
            SELECT id, title, category_id, habit_type, unit, target_value, frequency, is_active
            FROM habits
            WHERE is_active = 1
            ORDER BY created_at DESC
            LIMIT 20;
            """
        ).fetchall()
        payload["habits"] = [
            dict(r) for r in h_rows if _category_allowed(r["category_id"], allowed_categories)
        ]
        scopes_used.append("habits")

    # Recent notes metadata slice (only in chat / report when explicitly permitted)
    if scopes.include_notes and action_type in {"chat", "report"}:
        n_rows = conn.execute(
            """
            SELECT id, title, category_id, updated_at
            FROM notes
            ORDER BY updated_at DESC
            LIMIT 10;
            """
        ).fetchall()
        payload["recent_notes"] = [
            dict(r) for r in n_rows if _category_allowed(r["category_id"], allowed_categories)
        ]
        scopes_used.append("notes")

    # Analytics summary slice
    if scopes.include_analytics and action_type in {"chat", "weekly_plan", "report", "detect_unrealistic"}:
        completed_7d = conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE status = 'completed' AND completed_at >= ?;",
            (day_end_utc[:10],),
        ).fetchone()[0]
        payload["analytics_hint"] = {"completed_tasks_recent": completed_7d}
        scopes_used.append("analytics")

    est = estimate_tokens(json.dumps(payload, ensure_ascii=False))
    return BuiltContext(payload, list(allowed_categories), scopes_used, est)
