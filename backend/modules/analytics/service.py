"""Analytics KPI calculations, Periodic Reports, 9-step Weekly Review, and Achievements."""

from __future__ import annotations

import calendar as py_calendar
import json
from datetime import date, datetime, time, timedelta
from typing import Any

from backend.core.database import DatabaseManager, new_id, utc_now, utc_now_iso
from backend.core.exceptions import NotFoundError, ValidationError
from backend.core.jalali import (
    date_to_jalali,
    jalali_month_days,
    jalali_to_gregorian,
    saturday_week_bounds,
)
from backend.core.scheduler_engine import OccupiedInterval, compute_free_slots_for_day
from backend.core.timezone import (
    DEFAULT_TIMEZONE,
    format_utc_iso,
    now_in_timezone,
    parse_utc_iso,
    resolve_timezone,
)
from backend.modules.habits.service import HabitService

ACHIEVEMENT_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "code": "first_goal_progress",
        "title": "پیشرفت جدی هدف",
        "title_en": "Goal Momentum",
        "description": "رسیدن به حداقل ۵۰٪ پیشرفت در یک هدف",
        "category": "goals",
        "points": 50,
        "level": 1,
        "badge_icon": "target",
    },
    {
        "code": "goal_completed",
        "title": "فتح هدف",
        "title_en": "Goal Achieved",
        "description": "تکمیل کامل یک هدف تعریف‌شده",
        "category": "goals",
        "points": 100,
        "level": 2,
        "badge_icon": "trophy",
    },
    {
        "code": "project_completed",
        "title": "تحویل پروژه",
        "title_en": "Project Delivered",
        "description": "تکمیل موفق یک پروژه",
        "category": "projects",
        "points": 80,
        "level": 2,
        "badge_icon": "folder-check",
    },
    {
        "code": "habit_streak_7",
        "title": "استمرار هفتگی",
        "title_en": "7-Day Habit Streak",
        "description": "۷ روز پیاپی پایبندی به یک عادت",
        "category": "habits",
        "points": 50,
        "level": 1,
        "badge_icon": "flame",
    },
    {
        "code": "habit_streak_30",
        "title": "استمرار ماهانه",
        "title_en": "30-Day Habit Streak",
        "description": "۳۰ روز پیاپی پایبندی به یک عادت",
        "category": "habits",
        "points": 150,
        "level": 3,
        "badge_icon": "star",
    },
    {
        "code": "weekly_review_done",
        "title": "بازبینی منظم هفتگی",
        "title_en": "Weekly Reviewer",
        "description": "تکمیل و تأیید مرور هفتگی جمعه",
        "category": "reviews",
        "points": 60,
        "level": 1,
        "badge_icon": "check-circle",
    },
    {
        "code": "deep_focus_60",
        "title": "تمرکز عمیق",
        "title_en": "Deep Focus",
        "description": "ثبت حداقل ۶۰ دقیقه زمان واقعی روی یک تسک",
        "category": "focus",
        "points": 50,
        "level": 1,
        "badge_icon": "clock",
    },
    {
        "code": "time_accuracy_5",
        "title": "برآوردگر دقیق",
        "title_en": "Accurate Estimator",
        "description": "تکمیل ۵ تسک دارای زمان تخمینی و واقعی ثبت‌شده",
        "category": "planning",
        "points": 70,
        "level": 2,
        "badge_icon": "compass",
    },
)


class AnalyticsService:
    """Computes objective productivity KPIs, Weekly Reviews, and non-competitive milestones."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def _get_calendar_cfg(self, conn) -> tuple[str, str]:
        rows = conn.execute(
            "SELECT key, value_json FROM settings WHERE key IN ('general.timezone', 'general.calendar');"
        ).fetchall()
        raw = {r["key"]: json.loads(r["value_json"]) for r in rows}
        return raw.get("general.timezone", DEFAULT_TIMEZONE), raw.get("general.calendar", "jalali")

    def _period_bounds(self, period: str, anchor: date, cal_mode: str) -> tuple[date, date, date, date]:
        if period == "daily":
            prev_s = anchor - timedelta(days=1)
            return anchor, anchor, prev_s, prev_s
        if period == "weekly":
            cur_s, cur_e = saturday_week_bounds(anchor)
            return cur_s, cur_e, cur_s - timedelta(days=7), cur_e - timedelta(days=7)
        if period == "monthly":
            if cal_mode == "jalali":
                j = date_to_jalali(anchor)
                cur_s = jalali_to_gregorian(j.year, j.month, 1)
                cur_e = jalali_to_gregorian(j.year, j.month, jalali_month_days(j.year, j.month))
                prev_m = 12 if j.month == 1 else j.month - 1
                prev_y = j.year - 1 if j.month == 1 else j.year
                prev_s = jalali_to_gregorian(prev_y, prev_m, 1)
                prev_e = jalali_to_gregorian(prev_y, prev_m, jalali_month_days(prev_y, prev_m))
                return cur_s, cur_e, prev_s, prev_e
            cur_s = anchor.replace(day=1)
            cur_e = anchor.replace(day=py_calendar.monthrange(anchor.year, anchor.month)[1])
            prev_e = cur_s - timedelta(days=1)
            prev_s = prev_e.replace(day=1)
            return cur_s, cur_e, prev_s, prev_e
        raise ValidationError(f"Unsupported report period '{period}'.")

    def _metrics_for_window(self, conn, start_d: date, end_d: date, tz_name: str) -> dict[str, Any]:
        tz = resolve_timezone(tz_name)
        s_utc = format_utc_iso(datetime.combine(start_d, time(0, 0), tzinfo=tz))
        e_utc = format_utc_iso(datetime.combine(end_d + timedelta(days=1), time(0, 0), tzinfo=tz))
        now_iso = utc_now_iso()

        completed_cnt = conn.execute(
            """
            SELECT COUNT(*) AS cnt FROM tasks
            WHERE is_archived = 0 AND status = 'completed'
              AND completed_at IS NOT NULL AND completed_at >= ? AND completed_at < ?;
            """,
            (s_utc, e_utc),
        ).fetchone()["cnt"]

        planned_rows = conn.execute(
            """
            SELECT status FROM tasks
            WHERE is_archived = 0
              AND (
                (planned_start_utc >= ? AND planned_start_utc < ?)
                OR (deadline_utc >= ? AND deadline_utc < ?)
              );
            """,
            (s_utc, e_utc, s_utc, e_utc),
        ).fetchall()
        planned_total = len(planned_rows)
        planned_done = sum(1 for r in planned_rows if r["status"] == "completed")
        plan_pct = round((planned_done / planned_total) * 100.0, 1) if planned_total else 0.0

        overdue_cnt = conn.execute(
            """
            SELECT COUNT(*) AS cnt FROM tasks
            WHERE is_archived = 0 AND status != 'completed'
              AND deadline_utc IS NOT NULL AND deadline_utc < ?;
            """,
            (now_iso,),
        ).fetchone()["cnt"]

        # Time logged grouped by category
        time_rows = conn.execute(
            """
            SELECT COALESCE(t.category_id, 'uncategorized') AS category_id,
                   COALESCE(c.name, 'بدون دسته‌بندی') AS category_name,
                   COALESCE(c.color, '#64748b') AS color,
                   COALESCE(SUM(l.duration_seconds), 0) AS total_sec
            FROM task_time_logs l
            JOIN tasks t ON t.id = l.task_id
            LEFT JOIN categories c ON c.id = t.category_id
            WHERE l.started_at_utc >= ? AND l.started_at_utc < ?
            GROUP BY COALESCE(t.category_id, 'uncategorized')
            ORDER BY total_sec DESC;
            """,
            (s_utc, e_utc),
        ).fetchall()
        time_by_cat = [
            {
                "category_id": r["category_id"],
                "category_name": r["category_name"],
                "color": r["color"],
                "minutes": int(round(int(r["total_sec"]) / 60)),
            }
            for r in time_rows
        ]
        total_minutes = sum(item["minutes"] for item in time_by_cat)

        # Estimated vs Actual variance across tasks with both fields
        est_rows = conn.execute(
            """
            SELECT estimated_minutes, actual_minutes
            FROM tasks
            WHERE is_archived = 0 AND estimated_minutes IS NOT NULL AND actual_minutes > 0
              AND (
                (completed_at >= ? AND completed_at < ?)
                OR (updated_at >= ? AND updated_at < ?)
              );
            """,
            (s_utc, e_utc, s_utc, e_utc),
        ).fetchall()
        est_sum = sum(int(r["estimated_minutes"]) for r in est_rows)
        act_sum = sum(int(r["actual_minutes"]) for r in est_rows)
        var_min = act_sum - est_sum
        var_pct = round((var_min / est_sum) * 100.0, 1) if est_sum > 0 else 0.0

        # Habit adherence within date window
        habit_logs_rows = conn.execute(
            """
            SELECT completed FROM habit_logs
            WHERE log_date_local >= ? AND log_date_local <= ?;
            """,
            (start_d.isoformat(), end_d.isoformat()),
        ).fetchall()
        habits_logged = len(habit_logs_rows)
        habits_done = sum(1 for r in habit_logs_rows if r["completed"])

        return {
            "range_start_local": start_d.isoformat(),
            "range_end_local": end_d.isoformat(),
            "completed_tasks_count": int(completed_cnt),
            "planned_tasks_total": planned_total,
            "planned_tasks_completed": planned_done,
            "plan_completion_pct": plan_pct,
            "overdue_count": int(overdue_cnt),
            "total_minutes_logged": total_minutes,
            "time_by_category": time_by_cat,
            "estimated_vs_actual": {
                "sample_size": len(est_rows),
                "total_estimated_minutes": est_sum,
                "total_actual_minutes": act_sum,
                "variance_minutes": var_min,
                "variance_pct": var_pct,
            },
            "habits_logged_count": habits_logged,
            "habits_completed_count": habits_done,
        }

    def get_overview(self, *, period: str = "weekly", anchor_date_str: str | None = None) -> dict[str, Any]:
        with self.db.connection() as conn:
            tz_name, cal_mode = self._get_calendar_cfg(conn)
            if anchor_date_str:
                try:
                    anchor = date.fromisoformat(anchor_date_str.strip())
                except ValueError as exc:
                    raise ValidationError("anchor_date must be YYYY-MM-DD.") from exc
            else:
                anchor = now_in_timezone(tz_name).date()

            cur_s, cur_e, prev_s, prev_e = self._period_bounds(period, anchor, cal_mode)
            current = self._metrics_for_window(conn, cur_s, cur_e, tz_name)
            previous = self._metrics_for_window(conn, prev_s, prev_e, tz_name)

            # Daily and weekly plan completion rates for anchor
            daily_metrics = self._metrics_for_window(conn, anchor, anchor, tz_name)
            ws, we = saturday_week_bounds(anchor)
            weekly_metrics = self._metrics_for_window(conn, ws, we, tz_name)

            goals = conn.execute("SELECT status, computed_progress FROM goals WHERE status != 'archived';").fetchall()
            projects = conn.execute("SELECT status, progress FROM projects WHERE status != 'archived';").fetchall()
            active_goals = [g for g in goals if g["status"] == "active"]
            active_projs = [p for p in projects if p["status"] in ("planning", "active")]

        habits = HabitService(self.db).list_habits(active_only=True)
        avg_habit_adherence = (
            round(sum(h["metrics"]["adherence_30d_pct"] for h in habits) / len(habits), 1)
            if habits
            else 0.0
        )

        return {
            "period": period,
            "timezone": tz_name,
            "calendar_mode": cal_mode,
            "anchor_date": anchor.isoformat(),
            "current": current,
            "daily_plan_completion_pct": daily_metrics["plan_completion_pct"],
            "weekly_plan_completion_pct": weekly_metrics["plan_completion_pct"],
            "comparison": {
                "previous_range_start": prev_s.isoformat(),
                "previous_range_end": prev_e.isoformat(),
                "previous_completed_tasks": previous["completed_tasks_count"],
                "completed_tasks_delta": current["completed_tasks_count"] - previous["completed_tasks_count"],
                "previous_minutes_logged": previous["total_minutes_logged"],
                "minutes_logged_delta": current["total_minutes_logged"] - previous["total_minutes_logged"],
            },
            "goals_summary": {
                "active_count": len(active_goals),
                "completed_count": sum(1 for g in goals if g["status"] == "completed"),
                "average_progress": round(
                    sum(float(g["computed_progress"]) for g in active_goals) / len(active_goals), 1
                )
                if active_goals
                else 0.0,
            },
            "projects_summary": {
                "active_count": len(active_projs),
                "completed_count": sum(1 for p in projects if p["status"] == "completed"),
                "average_progress": round(
                    sum(float(p["progress"]) for p in active_projs) / len(active_projs), 1
                )
                if active_projs
                else 0.0,
            },
            "habits_summary": {
                "active_count": len(habits),
                "average_adherence_30d_pct": avg_habit_adherence,
                "best_active_streak": max((h["metrics"]["current_streak"] for h in habits), default=0),
            },
        }

    def get_periodic_report(self, *, report_type: str = "weekly", anchor_date_str: str | None = None) -> dict[str, Any]:
        if report_type not in ("daily", "weekly", "monthly"):
            raise ValidationError("report_type must be daily, weekly, or monthly.")
        key = f"reports.{report_type}_enabled"
        with self.db.connection() as conn:
            row = conn.execute("SELECT value_json FROM settings WHERE key = ?;", (key,)).fetchone()
            enabled = bool(json.loads(row["value_json"])) if row else True

        if not enabled:
            return {"report_type": report_type, "enabled": False, "data": None}

        overview = self.get_overview(period=report_type, anchor_date_str=anchor_date_str)
        return {"report_type": report_type, "enabled": True, "data": overview}

    # --- Friday 9-Step Weekly Review ---
    def _build_weekly_review_snapshot(self, conn, week_start: date, week_end: date, tz_name: str) -> dict[str, Any]:
        tz = resolve_timezone(tz_name)
        s_utc = format_utc_iso(datetime.combine(week_start, time(0, 0), tzinfo=tz))
        e_utc = format_utc_iso(datetime.combine(week_end + timedelta(days=1), time(0, 0), tzinfo=tz))
        now_iso = utc_now_iso()

        completed_tasks = [
            dict(r)
            for r in conn.execute(
                """
                SELECT id, title, priority, category_id, actual_minutes, completed_at
                FROM tasks WHERE is_archived = 0 AND status = 'completed'
                  AND completed_at >= ? AND completed_at < ?;
                """,
                (s_utc, e_utc),
            ).fetchall()
        ]
        overdue_tasks = [
            dict(r)
            for r in conn.execute(
                """
                SELECT id, title, priority, deadline_utc
                FROM tasks WHERE is_archived = 0 AND status != 'completed'
                  AND deadline_utc IS NOT NULL AND deadline_utc < ?;
                """,
                (now_iso,),
            ).fetchall()
        ]
        goals = [
            dict(r)
            for r in conn.execute("SELECT id, title, horizon, computed_progress FROM goals WHERE status = 'active';").fetchall()
        ]
        projects = [
            dict(r)
            for r in conn.execute("SELECT id, name, status, progress FROM projects WHERE status IN ('planning', 'active');").fetchall()
        ]
        win_metrics = self._metrics_for_window(conn, week_start, week_end, tz_name)

        # Next week capacity (Saturday..Friday following week_end)
        rules = [dict(r) for r in conn.execute("SELECT * FROM availability_rules;").fetchall()]
        exceptions = [dict(r) for r in conn.execute("SELECT * FROM availability_exceptions;").fetchall()]
        next_start = week_end + timedelta(days=1)
        next_end = next_start + timedelta(days=6)
        next_s_utc = format_utc_iso(datetime.combine(next_start, time(0, 0), tzinfo=tz))
        next_e_utc = format_utc_iso(datetime.combine(next_end + timedelta(days=1), time(0, 0), tzinfo=tz))
        occupied: list[OccupiedInterval] = []
        for ev in conn.execute(
            "SELECT id, title, start_at_utc, end_at_utc, category_id FROM events WHERE is_fixed = 1 AND all_day = 0 AND end_at_utc > ? AND start_at_utc < ?;",
            (next_s_utc, next_e_utc),
        ).fetchall():
            occupied.append(
                OccupiedInterval("event", ev["id"], ev["title"], parse_utc_iso(ev["start_at_utc"]), parse_utc_iso(ev["end_at_utc"]), ev["category_id"])
            )
        for blk in conn.execute(
            "SELECT id, title, start_at_utc, end_at_utc, category_id FROM time_blocks WHERE end_at_utc > ? AND start_at_utc < ?;",
            (next_s_utc, next_e_utc),
        ).fetchall():
            occupied.append(
                OccupiedInterval("time_block", blk["id"], blk["title"], parse_utc_iso(blk["start_at_utc"]), parse_utc_iso(blk["end_at_utc"]), blk["category_id"])
            )

        free_minutes_next_week = 0
        for d_off in range(7):
            slots = compute_free_slots_for_day(
                next_start + timedelta(days=d_off),
                weekly_rules=rules,
                exceptions=exceptions,
                occupied=occupied,
                tz_name=tz_name,
            )
            free_minutes_next_week += sum(s["duration_minutes"] for s in slots)

        ai_suggestions = [
            dict(r)
            for r in conn.execute("SELECT id, title, rationale, status FROM ai_suggestions WHERE status = 'pending' LIMIT 10;").fetchall()
        ]
        habits = HabitService(self.db).list_habits(active_only=True)

        return {
            "step_1_completed_tasks": completed_tasks,
            "step_2_overdue_tasks": overdue_tasks,
            "step_3_goals_and_projects": {"goals": goals, "projects": projects},
            "step_4_habits": [
                {"id": h["id"], "title": h["title"], "streak": h["metrics"]["current_streak"], "adherence_30d_pct": h["metrics"]["adherence_30d_pct"]}
                for h in habits
            ],
            "step_5_time_analysis": win_metrics["time_by_category"],
            "step_6_next_week_capacity": {
                "week_start_local": next_start.isoformat(),
                "week_end_local": next_end.isoformat(),
                "free_hours": round(free_minutes_next_week / 60.0, 1),
            },
            "step_7_ai_suggestions": ai_suggestions,
            "step_8_adjustments": "",
            "step_9_confirmed": False,
        }

    def list_weekly_reviews(self) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            rows = conn.execute("SELECT * FROM weekly_reviews ORDER BY week_start_local DESC;").fetchall()
            return [self._format_review(r) for r in rows]

    @staticmethod
    def _format_review(row) -> dict[str, Any]:
        try:
            steps_data = json.loads(row["steps_data_json"])
        except (json.JSONDecodeError, TypeError):
            steps_data = {}
        return {
            "id": row["id"],
            "week_start_local": row["week_start_local"],
            "week_end_local": row["week_end_local"],
            "current_step": row["current_step"],
            "steps_data": steps_data,
            "completed_tasks_count": row["completed_tasks_count"],
            "overdue_tasks_count": row["overdue_tasks_count"],
            "summary_notes": row["summary_notes"],
            "is_confirmed": bool(row["is_confirmed"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "confirmed_at": row["confirmed_at"],
        }

    def start_or_get_current_review(self) -> dict[str, Any]:
        with self.db.transaction() as conn:
            tz_name, _ = self._get_calendar_cfg(conn)
            today = now_in_timezone(tz_name).date()
            w_start, w_end = saturday_week_bounds(today)

            existing = conn.execute(
                "SELECT * FROM weekly_reviews WHERE week_start_local = ?;",
                (w_start.isoformat(),),
            ).fetchone()
            snapshot = self._build_weekly_review_snapshot(conn, w_start, w_end, tz_name)
            now_iso = utc_now_iso()

            if existing is not None:
                # Refresh live steps 1..7 while preserving user step_8 notes & step progress
                try:
                    prev_data = json.loads(existing["steps_data_json"])
                except (json.JSONDecodeError, TypeError):
                    prev_data = {}
                snapshot["step_8_adjustments"] = prev_data.get("step_8_adjustments", "")
                snapshot["step_9_confirmed"] = bool(existing["is_confirmed"])
                conn.execute(
                    """
                    UPDATE weekly_reviews
                    SET steps_data_json = ?, completed_tasks_count = ?, overdue_tasks_count = ?, updated_at = ?
                    WHERE id = ?;
                    """,
                    (
                        json.dumps(snapshot, ensure_ascii=False),
                        len(snapshot["step_1_completed_tasks"]),
                        len(snapshot["step_2_overdue_tasks"]),
                        now_iso,
                        existing["id"],
                    ),
                )
                row = conn.execute("SELECT * FROM weekly_reviews WHERE id = ?;", (existing["id"],)).fetchone()
                return self._format_review(row)

            rev_id = new_id()
            conn.execute(
                """
                INSERT INTO weekly_reviews (
                    id, week_start_local, week_end_local, current_step, steps_data_json,
                    completed_tasks_count, overdue_tasks_count, summary_notes, is_confirmed,
                    created_at, updated_at
                ) VALUES (?, ?, ?, 1, ?, ?, ?, '', 0, ?, ?);
                """,
                (
                    rev_id,
                    w_start.isoformat(),
                    w_end.isoformat(),
                    json.dumps(snapshot, ensure_ascii=False),
                    len(snapshot["step_1_completed_tasks"]),
                    len(snapshot["step_2_overdue_tasks"]),
                    now_iso,
                    now_iso,
                ),
            )
            row = conn.execute("SELECT * FROM weekly_reviews WHERE id = ?;", (rev_id,)).fetchone()
            return self._format_review(row)

    def update_weekly_review(
        self,
        review_id: str,
        *,
        current_step: int | None = None,
        adjustments_note: str | None = None,
        summary_notes: str | None = None,
    ) -> dict[str, Any]:
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM weekly_reviews WHERE id = ?;", (review_id,)).fetchone()
            if row is None:
                raise NotFoundError("Weekly review not found.", code="review_not_found")
            steps_data = json.loads(row["steps_data_json"] or "{}")
            if adjustments_note is not None:
                steps_data["step_8_adjustments"] = adjustments_note
            step_val = current_step if current_step is not None else row["current_step"]
            summary_val = summary_notes if summary_notes is not None else row["summary_notes"]
            conn.execute(
                """
                UPDATE weekly_reviews
                SET current_step = ?, steps_data_json = ?, summary_notes = ?, updated_at = ?
                WHERE id = ?;
                """,
                (step_val, json.dumps(steps_data, ensure_ascii=False), summary_val, now_iso, review_id),
            )
            updated = conn.execute("SELECT * FROM weekly_reviews WHERE id = ?;", (review_id,)).fetchone()
            return self._format_review(updated)

    def confirm_weekly_review(self, review_id: str, summary_notes: str | None = None) -> dict[str, Any]:
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM weekly_reviews WHERE id = ?;", (review_id,)).fetchone()
            if row is None:
                raise NotFoundError("Weekly review not found.", code="review_not_found")
            steps_data = json.loads(row["steps_data_json"] or "{}")
            steps_data["step_9_confirmed"] = True
            summary_val = summary_notes if summary_notes is not None else row["summary_notes"]
            conn.execute(
                """
                UPDATE weekly_reviews
                SET current_step = 9, steps_data_json = ?, summary_notes = ?,
                    is_confirmed = 1, confirmed_at = ?, updated_at = ?
                WHERE id = ?;
                """,
                (json.dumps(steps_data, ensure_ascii=False), summary_val, now_iso, now_iso, review_id),
            )
            updated = conn.execute("SELECT * FROM weekly_reviews WHERE id = ?;", (review_id,)).fetchone()
        self.evaluate_achievements()
        return self._format_review(updated)

    # --- Non-Competitive Achievements ---
    def evaluate_achievements(self) -> dict[str, Any]:
        now_iso = utc_now_iso()
        habits = HabitService(self.db).list_habits(active_only=False)
        best_streak = max((h["metrics"]["longest_streak"] for h in habits), default=0)

        with self.db.transaction() as conn:
            has_goal_50 = bool(
                conn.execute("SELECT 1 FROM goals WHERE computed_progress >= 50.0 LIMIT 1;").fetchone()
            )
            has_goal_done = bool(
                conn.execute("SELECT 1 FROM goals WHERE status = 'completed' LIMIT 1;").fetchone()
            )
            has_proj_done = bool(
                conn.execute("SELECT 1 FROM projects WHERE status = 'completed' LIMIT 1;").fetchone()
            )
            has_review = bool(
                conn.execute("SELECT 1 FROM weekly_reviews WHERE is_confirmed = 1 LIMIT 1;").fetchone()
            )
            has_focus_60 = bool(
                conn.execute("SELECT 1 FROM tasks WHERE actual_minutes >= 60 LIMIT 1;").fetchone()
            )
            acc_count = conn.execute(
                "SELECT COUNT(*) AS cnt FROM tasks WHERE status = 'completed' AND estimated_minutes IS NOT NULL AND actual_minutes > 0;"
            ).fetchone()["cnt"]

            checks = {
                "first_goal_progress": has_goal_50,
                "goal_completed": has_goal_done,
                "project_completed": has_proj_done,
                "habit_streak_7": best_streak >= 7,
                "habit_streak_30": best_streak >= 30,
                "weekly_review_done": has_review,
                "deep_focus_60": has_focus_60,
                "time_accuracy_5": int(acc_count) >= 5,
            }

            existing_codes = {
                r["code"]: dict(r)
                for r in conn.execute("SELECT * FROM achievements;").fetchall()
            }

            for item in ACHIEVEMENT_CATALOG:
                code = item["code"]
                unlocked = checks.get(code, False)
                if code not in existing_codes:
                    conn.execute(
                        """
                        INSERT INTO achievements (
                            id, code, title, description, category, points, level,
                            badge_icon, unlocked_at, metadata_json, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '{}', ?);
                        """,
                        (
                            new_id(),
                            code,
                            item["title"],
                            item["description"],
                            item["category"],
                            item["points"],
                            item["level"],
                            item["badge_icon"],
                            now_iso if unlocked else None,
                            now_iso,
                        ),
                    )
                elif unlocked and existing_codes[code]["unlocked_at"] is None:
                    conn.execute(
                        "UPDATE achievements SET unlocked_at = ? WHERE code = ?;",
                        (now_iso, code),
                    )

            all_rows = conn.execute("SELECT * FROM achievements ORDER BY level ASC, points ASC;").fetchall()

        unlocked_list = [dict(r) for r in all_rows if r["unlocked_at"] is not None]
        locked_list = [dict(r) for r in all_rows if r["unlocked_at"] is None]
        total_points = sum(int(r["points"]) for r in unlocked_list)
        return {
            "points": total_points,
            "level": 1 + (total_points // 100),
            "unlocked": unlocked_list,
            "locked": locked_list,
        }
