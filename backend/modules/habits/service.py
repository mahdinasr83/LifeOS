"""Service layer for Habit Tracker: logging, streaks, adherence %, and monthly progress reports."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from backend.core.database import DatabaseManager, new_id, utc_now_iso
from backend.core.exceptions import NotFoundError, ValidationError
from backend.core.jalali import date_to_jalali, jalali_month_days, jalali_to_gregorian
from backend.core.timezone import DEFAULT_TIMEZONE, now_in_timezone
from backend.modules.habits.schemas import (
    HabitCreateRequest,
    HabitLogUpsertRequest,
    HabitUpdateRequest,
)
from backend.modules.tasks.repository import ensure_foreign_refs_exist


def compute_habit_metrics(
    *,
    habit_row,
    logs: list,
    today_local: date,
) -> dict[str, Any]:
    """Compute current streak, longest streak, 30d adherence %, and 30-day calendar series."""
    logs_by_date: dict[str, dict[str, Any]] = {
        r["log_date_local"]: {
            "id": r["id"],
            "completed": bool(r["completed"]),
            "value": float(r["value"]),
            "note": r["note"],
        }
        for r in logs
    }

    # Build 30-day window ending today_local
    calendar_30d: list[dict[str, Any]] = []
    completed_30d = 0
    for offset in range(29, -1, -1):
        d = today_local - timedelta(days=offset)
        iso = d.isoformat()
        entry = logs_by_date.get(iso)
        is_done = bool(entry and entry["completed"])
        if is_done:
            completed_30d += 1
        calendar_30d.append(
            {
                "date_local": iso,
                "jalali_slash": date_to_jalali(d).slash_format(),
                "completed": is_done,
                "value": entry["value"] if entry else 0.0,
            }
        )

    # Current & longest daily streak
    completed_dates = sorted(
        date.fromisoformat(d_str) for d_str, info in logs_by_date.items() if info["completed"]
    )
    completed_set = set(completed_dates)

    # Current streak: allow today or yesterday as active anchor
    cur_streak = 0
    cursor = today_local if today_local in completed_set else (today_local - timedelta(days=1))
    while cursor in completed_set:
        cur_streak += 1
        cursor -= timedelta(days=1)

    longest_streak = 0
    run = 0
    prev_d: date | None = None
    for d in completed_dates:
        if prev_d is not None and (d - prev_d).days == 1:
            run += 1
        else:
            run = 1
        longest_streak = max(longest_streak, run)
        prev_d = d

    # Adherence over active window (up to 30 days since creation)
    created_date = date.fromisoformat(habit_row["created_at"][:10])
    active_days = max(1, min(30, (today_local - created_date).days + 1))
    if habit_row["frequency"] == "weekly":
        expected_in_window = max(1.0, (active_days / 7.0) * float(habit_row["target_days_per_week"]))
        adherence_pct = min(100.0, round((completed_30d / expected_in_window) * 100.0, 2))
    else:
        adherence_pct = min(100.0, round((completed_30d / active_days) * 100.0, 2))

    today_entry = logs_by_date.get(today_local.isoformat())
    return {
        "current_streak": cur_streak,
        "longest_streak": longest_streak,
        "adherence_30d_pct": adherence_pct,
        "completed_last_30d": completed_30d,
        "today_logged": today_entry is not None,
        "today_completed": bool(today_entry and today_entry["completed"]),
        "today_value": today_entry["value"] if today_entry else 0.0,
        "calendar_30d": calendar_30d,
    }


class HabitService:
    """Manages Simple and Quantified habits, logs, streaks, and monthly reports."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def _hydrate_habits(self, conn, rows: list) -> list[dict[str, Any]]:
        if not rows:
            return []
        today_local = now_in_timezone(DEFAULT_TIMEZONE).date()
        cat_map = {r["id"]: dict(r) for r in conn.execute("SELECT id, name, color FROM categories;").fetchall()}
        habit_ids = [r["id"] for r in rows]
        ph = ",".join("?" for _ in habit_ids)

        logs_by_habit: dict[str, list] = {hid: [] for hid in habit_ids}
        for log in conn.execute(
            f"SELECT * FROM habit_logs WHERE habit_id IN ({ph}) ORDER BY log_date_local ASC;",
            habit_ids,
        ).fetchall():
            logs_by_habit[log["habit_id"]].append(log)

        results: list[dict[str, Any]] = []
        for r in rows:
            cat = cat_map.get(r["category_id"]) if r["category_id"] else None
            metrics = compute_habit_metrics(
                habit_row=r,
                logs=logs_by_habit[r["id"]],
                today_local=today_local,
            )
            results.append(
                {
                    "id": r["id"],
                    "title": r["title"],
                    "description": r["description"],
                    "category_id": r["category_id"],
                    "category_name": cat["name"] if cat else None,
                    "category_color": cat["color"] if cat else None,
                    "habit_type": r["habit_type"],
                    "unit": r["unit"],
                    "target_value": float(r["target_value"]),
                    "frequency": r["frequency"],
                    "target_days_per_week": int(r["target_days_per_week"]),
                    "reminder_time_local": r["reminder_time_local"],
                    "is_active": bool(r["is_active"]),
                    "metrics": metrics,
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                }
            )
        return results

    def list_habits(self, *, active_only: bool = False, category_id: str | None = None) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if active_only:
            clauses.append("is_active = 1")
        if category_id:
            clauses.append("category_id = ?")
            params.append(category_id)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.db.connection() as conn:
            rows = conn.execute(
                f"SELECT * FROM habits {where_sql} ORDER BY is_active DESC, created_at DESC;",
                params,
            ).fetchall()
            return self._hydrate_habits(conn, rows)

    def get_habit(self, habit_id: str) -> dict[str, Any]:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM habits WHERE id = ?;", (habit_id,)).fetchone()
            if row is None:
                raise NotFoundError(f"Habit '{habit_id}' not found.", code="habit_not_found")
            return self._hydrate_habits(conn, [row])[0]

    def create_habit(self, payload: HabitCreateRequest) -> dict[str, Any]:
        habit_id = new_id()
        now_iso = utc_now_iso()
        target_val = 1.0 if payload.habit_type == "simple" else payload.target_value

        with self.db.transaction() as conn:
            ensure_foreign_refs_exist(conn, category_id=payload.category_id)
            conn.execute(
                """
                INSERT INTO habits (
                    id, title, description, category_id, habit_type, unit, target_value,
                    frequency, target_days_per_week, reminder_time_local, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    habit_id,
                    payload.title,
                    payload.description.strip(),
                    payload.category_id,
                    payload.habit_type,
                    payload.unit.strip(),
                    target_val,
                    payload.frequency,
                    payload.target_days_per_week,
                    payload.reminder_time_local,
                    1 if payload.is_active else 0,
                    now_iso,
                    now_iso,
                ),
            )
            row = conn.execute("SELECT * FROM habits WHERE id = ?;", (habit_id,)).fetchone()
            return self._hydrate_habits(conn, [row])[0]

    def update_habit(self, habit_id: str, payload: HabitUpdateRequest) -> dict[str, Any]:
        patch = payload.model_dump(exclude_unset=True)
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            existing = conn.execute("SELECT * FROM habits WHERE id = ?;", (habit_id,)).fetchone()
            if existing is None:
                raise NotFoundError(f"Habit '{habit_id}' not found.", code="habit_not_found")
            merged = dict(existing)
            if "is_active" in patch and patch["is_active"] is not None:
                patch["is_active"] = 1 if patch["is_active"] else 0
            if "title" in patch and patch["title"] is not None:
                patch["title"] = patch["title"].strip()
            if "description" in patch and patch["description"] is not None:
                patch["description"] = patch["description"].strip()
            if "unit" in patch and patch["unit"] is not None:
                patch["unit"] = patch["unit"].strip()
            merged.update(patch)
            ensure_foreign_refs_exist(conn, category_id=patch.get("category_id"))

            conn.execute(
                """
                UPDATE habits SET
                    title = ?, description = ?, category_id = ?, habit_type = ?, unit = ?,
                    target_value = ?, frequency = ?, target_days_per_week = ?,
                    reminder_time_local = ?, is_active = ?, updated_at = ?
                WHERE id = ?;
                """,
                (
                    merged["title"],
                    merged["description"],
                    merged["category_id"],
                    merged["habit_type"],
                    merged["unit"],
                    merged["target_value"],
                    merged["frequency"],
                    merged["target_days_per_week"],
                    merged["reminder_time_local"],
                    merged["is_active"],
                    now_iso,
                    habit_id,
                ),
            )
            row = conn.execute("SELECT * FROM habits WHERE id = ?;", (habit_id,)).fetchone()
            return self._hydrate_habits(conn, [row])[0]

    def delete_habit(self, habit_id: str) -> None:
        with self.db.transaction() as conn:
            found = conn.execute("SELECT id FROM habits WHERE id = ?;", (habit_id,)).fetchone()
            if found is None:
                raise NotFoundError(f"Habit '{habit_id}' not found.", code="habit_not_found")
            conn.execute("DELETE FROM habits WHERE id = ?;", (habit_id,))

    # --- Habit Logs ---
    def list_logs(
        self,
        *,
        habit_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if habit_id:
            clauses.append("habit_id = ?")
            params.append(habit_id)
        if start_date:
            clauses.append("log_date_local >= ?")
            params.append(start_date)
        if end_date:
            clauses.append("log_date_local <= ?")
            params.append(end_date)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.db.connection() as conn:
            rows = conn.execute(
                f"SELECT * FROM habit_logs {where_sql} ORDER BY log_date_local DESC;",
                params,
            ).fetchall()
            return [
                {
                    "id": r["id"],
                    "habit_id": r["habit_id"],
                    "log_date_local": r["log_date_local"],
                    "logged_at_utc": r["logged_at_utc"],
                    "completed": bool(r["completed"]),
                    "value": float(r["value"]),
                    "note": r["note"],
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                }
                for r in rows
            ]

    def upsert_log(self, payload: HabitLogUpsertRequest) -> dict[str, Any]:
        log_date = payload.log_date_local or now_in_timezone(DEFAULT_TIMEZONE).date().isoformat()
        try:
            date.fromisoformat(log_date)
        except ValueError as exc:
            raise ValidationError("Invalid log_date_local date.") from exc

        now_iso = utc_now_iso()
        log_id = new_id()

        with self.db.transaction() as conn:
            habit = conn.execute("SELECT * FROM habits WHERE id = ?;", (payload.habit_id,)).fetchone()
            if habit is None:
                raise NotFoundError(f"Habit '{payload.habit_id}' not found.", code="habit_not_found")

            if habit["habit_type"] == "simple":
                completed = True if payload.completed is None else payload.completed
                val = 1.0 if completed else 0.0
            else:
                val = float(payload.value if payload.value is not None else habit["target_value"])
                completed = (
                    payload.completed
                    if payload.completed is not None
                    else (val >= float(habit["target_value"]))
                )

            conn.execute(
                """
                INSERT INTO habit_logs (
                    id, habit_id, log_date_local, logged_at_utc, completed, value, note, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(habit_id, log_date_local) DO UPDATE SET
                    logged_at_utc = excluded.logged_at_utc,
                    completed = excluded.completed,
                    value = excluded.value,
                    note = excluded.note,
                    updated_at = excluded.updated_at;
                """,
                (
                    log_id,
                    payload.habit_id,
                    log_date,
                    now_iso,
                    1 if completed else 0,
                    val,
                    payload.note.strip(),
                    now_iso,
                    now_iso,
                ),
            )
            row = conn.execute(
                "SELECT * FROM habit_logs WHERE habit_id = ? AND log_date_local = ?;",
                (payload.habit_id, log_date),
            ).fetchone()
            return {
                "id": row["id"],
                "habit_id": row["habit_id"],
                "log_date_local": row["log_date_local"],
                "logged_at_utc": row["logged_at_utc"],
                "completed": bool(row["completed"]),
                "value": float(row["value"]),
                "note": row["note"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }

    def delete_log(self, log_id: str) -> None:
        with self.db.transaction() as conn:
            found = conn.execute("SELECT id FROM habit_logs WHERE id = ?;", (log_id,)).fetchone()
            if found is None:
                raise NotFoundError("Habit log not found.", code="habit_log_not_found")
            conn.execute("DELETE FROM habit_logs WHERE id = ?;", (log_id,))

    def get_monthly_report(
        self,
        habit_id: str,
        *,
        jalali_year: int | None = None,
        jalali_month: int | None = None,
    ) -> dict[str, Any]:
        today = now_in_timezone(DEFAULT_TIMEZONE).date()
        j_today = date_to_jalali(today)
        jy = jalali_year or j_today.year
        jm = jalali_month or j_today.month
        days_in_month = jalali_month_days(jy, jm)

        start_g = jalali_to_gregorian(jy, jm, 1)
        end_g = jalali_to_gregorian(jy, jm, days_in_month)

        with self.db.connection() as conn:
            habit = conn.execute("SELECT * FROM habits WHERE id = ?;", (habit_id,)).fetchone()
            if habit is None:
                raise NotFoundError(f"Habit '{habit_id}' not found.", code="habit_not_found")
            logs = conn.execute(
                """
                SELECT * FROM habit_logs
                WHERE habit_id = ? AND log_date_local >= ? AND log_date_local <= ?
                ORDER BY log_date_local ASC;
                """,
                (habit_id, start_g.isoformat(), end_g.isoformat()),
            ).fetchall()

        log_map = {r["log_date_local"]: r for r in logs}
        series: list[dict[str, Any]] = []
        completed_days = 0
        total_value = 0.0
        for day_num in range(1, days_in_month + 1):
            g_day = jalali_to_gregorian(jy, jm, day_num)
            row = log_map.get(g_day.isoformat())
            done = bool(row and row["completed"])
            val = float(row["value"]) if row else 0.0
            if done:
                completed_days += 1
            total_value += val
            series.append(
                {
                    "jalali_day": day_num,
                    "date_local": g_day.isoformat(),
                    "completed": done,
                    "value": val,
                }
            )

        elapsed_days = days_in_month if end_g <= today else max(1, (today - start_g).days + 1)
        adherence_pct = min(100.0, round((completed_days / elapsed_days) * 100.0, 2))
        return {
            "habit_id": habit_id,
            "habit_title": habit["title"],
            "habit_type": habit["habit_type"],
            "unit": habit["unit"],
            "target_value": float(habit["target_value"]),
            "jalali_year": jy,
            "jalali_month": jm,
            "days_in_month": days_in_month,
            "completed_days": completed_days,
            "total_value": round(total_value, 2),
            "adherence_pct": adherence_pct,
            "series": series,
        }
