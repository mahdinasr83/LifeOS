"""Notification evaluation engine (tasks, events, habits, overdue, daily summary, conflicts, Friday review)."""

from __future__ import annotations

import json
import secrets
from datetime import datetime, timedelta
from typing import Any

from backend.core.database import DatabaseManager, new_id, utc_now, utc_now_iso
from backend.core.exceptions import NotFoundError
from backend.core.scheduler_engine import OccupiedInterval, detect_window_conflicts
from backend.core.security import SecretVault
from backend.core.timezone import (
    DEFAULT_TIMEZONE,
    format_utc_iso,
    lifeos_weekday,
    parse_utc_iso,
    utc_to_local,
)
from backend.modules.notifications.schemas import NotificationPreferencesUpdate

COMPANION_TOKEN_VAULT_KEY = "companion_ipc_token"

DEFAULT_NOTIFICATION_PREFS: dict[str, Any] = {
    "enabled": True,
    "sound_enabled": True,
    "windows_enabled": True,
    "in_app_enabled": True,
    "event_lead_minutes": 15,
    "daily_summary_time": "08:30",
    "weekly_review_day": "friday",
    "weekly_review_time": "10:00",
    "types": {
        "task": True,
        "event": True,
        "habit": True,
        "overdue": True,
        "daily_summary": True,
        "conflict": True,
        "weekly_review": True,
    },
}


def ensure_companion_ipc_token(vault: SecretVault) -> str:
    """Ensure a Windows DPAPI-protected local IPC token exists for the Companion service."""
    existing = vault.get_secret(COMPANION_TOKEN_VAULT_KEY)
    if existing:
        return existing
    token = secrets.token_urlsafe(32)
    vault.set_secret(COMPANION_TOKEN_VAULT_KEY, token)
    return token


def _format_notification(row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "notification_type": row["notification_type"],
        "title": row["title"],
        "body": row["body"],
        "entity_type": row["entity_type"],
        "entity_id": row["entity_id"],
        "scheduled_for_utc": row["scheduled_for_utc"],
        "status": row["status"],
        "delivered_via": row["delivered_via"],
        "created_at": row["created_at"],
        "delivered_at": row["delivered_at"],
    }


class NotificationService:
    """Evaluates due reminders/digests/conflicts and manages in-app & Windows Companion delivery."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def get_preferences(self) -> dict[str, Any]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT key, value_json FROM settings WHERE section = 'notifications';"
            ).fetchall()
        prefs = {
            "enabled": DEFAULT_NOTIFICATION_PREFS["enabled"],
            "sound_enabled": DEFAULT_NOTIFICATION_PREFS["sound_enabled"],
            "windows_enabled": DEFAULT_NOTIFICATION_PREFS["windows_enabled"],
            "in_app_enabled": DEFAULT_NOTIFICATION_PREFS["in_app_enabled"],
            "event_lead_minutes": DEFAULT_NOTIFICATION_PREFS["event_lead_minutes"],
            "daily_summary_time": DEFAULT_NOTIFICATION_PREFS["daily_summary_time"],
            "weekly_review_day": DEFAULT_NOTIFICATION_PREFS["weekly_review_day"],
            "weekly_review_time": DEFAULT_NOTIFICATION_PREFS["weekly_review_time"],
            "types": dict(DEFAULT_NOTIFICATION_PREFS["types"]),
        }
        for r in rows:
            field = r["key"].split(".", 1)[1] if "." in r["key"] else r["key"]
            try:
                val = json.loads(r["value_json"])
            except json.JSONDecodeError:
                continue
            if field == "types" and isinstance(val, dict):
                prefs["types"].update(val)
            elif field in prefs:
                prefs[field] = val
        return prefs

    def update_preferences(self, payload: NotificationPreferencesUpdate) -> dict[str, Any]:
        current = self.get_preferences()
        patch = payload.model_dump(exclude_none=True)
        if "types" in patch:
            current["types"].update(patch.pop("types"))
        current.update(patch)
        now_iso = utc_now_iso()

        with self.db.transaction() as conn:
            for field, val in current.items():
                conn.execute(
                    """
                    INSERT INTO settings (key, value_json, section, updated_at)
                    VALUES (?, ?, 'notifications', ?)
                    ON CONFLICT(key) DO UPDATE SET
                        value_json = excluded.value_json,
                        updated_at = excluded.updated_at;
                    """,
                    (f"notifications.{field}", json.dumps(val), now_iso),
                )
        return current

    def _enqueue_if_absent(
        self,
        conn,
        *,
        notification_type: str,
        title: str,
        body: str,
        entity_type: str | None,
        entity_id: str | None,
        scheduled_for_utc: str,
        dedup_since_utc: str | None = None,
        created_at_iso: str | None = None,
    ) -> dict[str, Any] | None:
        if dedup_since_utc:
            existing = conn.execute(
                """
                SELECT id FROM notifications_queue
                WHERE notification_type = ? AND COALESCE(entity_type, '') = COALESCE(?, '')
                  AND COALESCE(entity_id, '') = COALESCE(?, '')
                  AND created_at >= ?;
                """,
                (notification_type, entity_type, entity_id, dedup_since_utc),
            ).fetchone()
        else:
            existing = conn.execute(
                """
                SELECT id FROM notifications_queue
                WHERE notification_type = ? AND COALESCE(entity_type, '') = COALESCE(?, '')
                  AND COALESCE(entity_id, '') = COALESCE(?, '')
                  AND scheduled_for_utc = ?;
                """,
                (notification_type, entity_type, entity_id, scheduled_for_utc),
            ).fetchone()

        if existing is not None:
            return None

        nid = new_id()
        now_iso = created_at_iso or utc_now_iso()
        conn.execute(
            """
            INSERT INTO notifications_queue (
                id, notification_type, title, body, entity_type, entity_id,
                scheduled_for_utc, status, delivered_via, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', '', ?);
            """,
            (nid, notification_type, title, body, entity_type, entity_id, scheduled_for_utc, now_iso),
        )
        row = conn.execute("SELECT * FROM notifications_queue WHERE id = ?;", (nid,)).fetchone()
        return _format_notification(row)

    def evaluate_due_notifications(self, *, now_override: datetime | None = None) -> list[dict[str, Any]]:
        """Evaluate all 7 PRD notification sources and enqueue any due alerts without duplicating."""
        prefs = self.get_preferences()
        if not prefs["enabled"]:
            return []

        now = now_override or utc_now()
        now_iso = format_utc_iso(now)
        types_enabled = prefs["types"]

        with self.db.transaction() as conn:
            tz_row = conn.execute("SELECT value_json FROM settings WHERE key = 'general.timezone';").fetchone()
            tz_name = json.loads(tz_row["value_json"]) if tz_row else DEFAULT_TIMEZONE
            local_now = utc_to_local(now, tz_name)
            today_local_str = local_now.date().isoformat()
            today_start_utc = format_utc_iso(
                local_now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(now.tzinfo)
            )
            created_items: list[dict[str, Any]] = []

            # 1. Task & custom reminders
            if types_enabled.get("task", True):
                due_rems = conn.execute(
                    """
                    SELECT r.*, t.title AS task_title, t.status AS task_status
                    FROM reminders r
                    LEFT JOIN tasks t ON t.id = r.task_id
                    WHERE r.is_sent = 0 AND r.is_dismissed = 0 AND r.remind_at_utc <= ?;
                    """,
                    (now_iso,),
                ).fetchall()
                for rem in due_rems:
                    if rem["task_status"] == "completed":
                        conn.execute(
                            "UPDATE reminders SET is_sent = 1, sent_at_utc = ?, updated_at = ? WHERE id = ?;",
                            (now_iso, now_iso, rem["id"]),
                        )
                        continue
                    item = self._enqueue_if_absent(
                        conn,
                        notification_type="task",
                        title=rem["task_title"] or "یادآوری تسک",
                        body="زمان یادآوری تنظیم‌شده فرا رسیده است.",
                        entity_type=rem["entity_type"],
                        entity_id=rem["entity_id"],
                        scheduled_for_utc=rem["remind_at_utc"],
                        created_at_iso=now_iso,
                    )
                    conn.execute(
                        "UPDATE reminders SET is_sent = 1, sent_at_utc = ?, updated_at = ? WHERE id = ?;",
                        (now_iso, now_iso, rem["id"]),
                    )
                    if item:
                        created_items.append(item)

            # 2. Upcoming Events (within event_lead_minutes)
            if types_enabled.get("event", True):
                lead_end_iso = format_utc_iso(now + timedelta(minutes=int(prefs["event_lead_minutes"])))
                events = conn.execute(
                    """
                    SELECT * FROM events
                    WHERE start_at_utc >= ? AND start_at_utc <= ?;
                    """,
                    (now_iso, lead_end_iso),
                ).fetchall()
                for ev in events:
                    item = self._enqueue_if_absent(
                        conn,
                        notification_type="event",
                        title=f"رویداد نزدیک: {ev['title']}",
                        body=ev["location"] or "رویداد برنامه‌ریزی‌شده به‌زودی آغاز می‌شود.",
                        entity_type="event",
                        entity_id=ev["id"],
                        scheduled_for_utc=ev["start_at_utc"],
                        created_at_iso=now_iso,
                    )
                    if item:
                        created_items.append(item)

            # 3. Daily Habit Reminders
            if types_enabled.get("habit", True):
                hhmm_now = local_now.strftime("%H:%M")
                habits = conn.execute(
                    "SELECT * FROM habits WHERE is_active = 1 AND reminder_time_local IS NOT NULL AND reminder_time_local <= ?;",
                    (hhmm_now,),
                ).fetchall()
                for h in habits:
                    logged = conn.execute(
                        "SELECT completed FROM habit_logs WHERE habit_id = ? AND log_date_local = ?;",
                        (h["id"], today_local_str),
                    ).fetchone()
                    if logged and logged["completed"]:
                        continue
                    item = self._enqueue_if_absent(
                        conn,
                        notification_type="habit",
                        title=f"یادآوری عادت: {h['title']}",
                        body="ثبت عادت روزانه فراموش نشود.",
                        entity_type="habit",
                        entity_id=h["id"],
                        scheduled_for_utc=now_iso,
                        dedup_since_utc=today_start_utc,
                        created_at_iso=now_iso,
                    )
                    if item:
                        created_items.append(item)

            # 4. Overdue Tasks (deduped per local day)
            if types_enabled.get("overdue", True):
                overdue_tasks = conn.execute(
                    """
                    SELECT id, title, deadline_utc FROM tasks
                    WHERE is_archived = 0 AND status != 'completed'
                      AND deadline_utc IS NOT NULL AND deadline_utc < ?;
                    """,
                    (now_iso,),
                ).fetchall()
                for t_row in overdue_tasks:
                    item = self._enqueue_if_absent(
                        conn,
                        notification_type="overdue",
                        title=f"تسک عقب‌افتاده: {t_row['title']}",
                        body="موعد این تسک گذشته است و نیاز به بررسی یا زمان‌بندی مجدد دارد.",
                        entity_type="task",
                        entity_id=t_row["id"],
                        scheduled_for_utc=t_row["deadline_utc"],
                        dedup_since_utc=today_start_utc,
                        created_at_iso=now_iso,
                    )
                    if item:
                        created_items.append(item)

            # 5. Daily Summary Digest
            if types_enabled.get("daily_summary", True):
                if local_now.strftime("%H:%M") >= prefs["daily_summary_time"]:
                    open_cnt = conn.execute(
                        "SELECT COUNT(*) AS cnt FROM tasks WHERE is_archived = 0 AND status != 'completed';"
                    ).fetchone()["cnt"]
                    overdue_cnt = conn.execute(
                        "SELECT COUNT(*) AS cnt FROM tasks WHERE is_archived = 0 AND status != 'completed' AND deadline_utc IS NOT NULL AND deadline_utc < ?;",
                        (now_iso,),
                    ).fetchone()["cnt"]
                    item = self._enqueue_if_absent(
                        conn,
                        notification_type="daily_summary",
                        title="خلاصه برنامه امروز LifeOS",
                        body=f"{open_cnt} تسک باز و {overdue_cnt} تسک عقب‌افتاده دارید.",
                        entity_type="system",
                        entity_id=f"daily_{today_local_str}",
                        scheduled_for_utc=now_iso,
                        dedup_since_utc=today_start_utc,
                        created_at_iso=now_iso,
                    )
                    if item:
                        created_items.append(item)

            # 6. Schedule Conflicts on upcoming time blocks (next 24h)
            if types_enabled.get("conflict", True):
                horizon_iso = format_utc_iso(now + timedelta(hours=24))
                blocks = conn.execute(
                    "SELECT * FROM time_blocks WHERE end_at_utc > ? AND start_at_utc < ?;",
                    (now_iso, horizon_iso),
                ).fetchall()
                if blocks:
                    rules = [dict(r) for r in conn.execute("SELECT * FROM availability_rules;").fetchall()]
                    exceptions = [dict(r) for r in conn.execute("SELECT * FROM availability_exceptions;").fetchall()]
                    occupied: list[OccupiedInterval] = [
                        OccupiedInterval(
                            kind="time_block",
                            id=b["id"],
                            title=b["title"],
                            start_utc=parse_utc_iso(b["start_at_utc"]),
                            end_utc=parse_utc_iso(b["end_at_utc"]),
                            category_id=b["category_id"],
                        )
                        for b in blocks
                    ]
                    for ev in conn.execute(
                        "SELECT * FROM events WHERE is_fixed = 1 AND all_day = 0 AND end_at_utc > ? AND start_at_utc < ?;",
                        (now_iso, horizon_iso),
                    ).fetchall():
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
                    for b in blocks:
                        conflicts = detect_window_conflicts(
                            start_utc=parse_utc_iso(b["start_at_utc"]),
                            end_utc=parse_utc_iso(b["end_at_utc"]),
                            category_id=b["category_id"],
                            weekly_rules=rules,
                            exceptions=exceptions,
                            occupied=occupied,
                            ignore_block_id=b["id"],
                            tz_name=tz_name,
                        )
                        if conflicts:
                            item = self._enqueue_if_absent(
                                conn,
                                notification_type="conflict",
                                title=f"تداخل زمانی: {b['title']}",
                                body=conflicts[0].message,
                                entity_type="time_block",
                                entity_id=b["id"],
                                scheduled_for_utc=b["start_at_utc"],
                                dedup_since_utc=today_start_utc,
                                created_at_iso=now_iso,
                            )
                            if item:
                                created_items.append(item)

            # 7. Friday Weekly Review reminder
            if types_enabled.get("weekly_review", True):
                if (
                    lifeos_weekday(local_now.date()) == prefs["weekly_review_day"]
                    and local_now.strftime("%H:%M") >= prefs["weekly_review_time"]
                ):
                    item = self._enqueue_if_absent(
                        conn,
                        notification_type="weekly_review",
                        title="زمان مرور هفتگی LifeOS",
                        body="برای مرور عملکرد هفته و برنامه‌ریزی هفته آینده آماده شوید.",
                        entity_type="review",
                        entity_id=f"weekly_{today_local_str}",
                        scheduled_for_utc=now_iso,
                        dedup_since_utc=today_start_utc,
                        created_at_iso=now_iso,
                    )
                    if item:
                        created_items.append(item)

        return created_items

    def list_notifications(
        self,
        *,
        status: str | None = None,
        notification_type: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if notification_type:
            clauses.append("notification_type = ?")
            params.append(notification_type)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(max(1, min(limit, 200)))
        with self.db.connection() as conn:
            rows = conn.execute(
                f"SELECT * FROM notifications_queue {where_sql} ORDER BY created_at DESC, rowid DESC LIMIT ?;",
                params,
            ).fetchall()
            return [_format_notification(r) for r in rows]

    def update_status(self, notification_id: str, new_status: str, delivered_via: str | None = None) -> dict[str, Any]:
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            existing = conn.execute("SELECT * FROM notifications_queue WHERE id = ?;", (notification_id,)).fetchone()
            if existing is None:
                raise NotFoundError(f"Notification '{notification_id}' not found.", code="notification_not_found")
            via = delivered_via or existing["delivered_via"]
            delivered_at = existing["delivered_at"] or (now_iso if new_status in ("delivered", "read") else None)
            conn.execute(
                "UPDATE notifications_queue SET status = ?, delivered_via = ?, delivered_at = ? WHERE id = ?;",
                (new_status, via, delivered_at, notification_id),
            )
            row = conn.execute("SELECT * FROM notifications_queue WHERE id = ?;", (notification_id,)).fetchone()
            return _format_notification(row)

    def mark_all_read(self) -> int:
        with self.db.transaction() as conn:
            cur = conn.execute(
                "UPDATE notifications_queue SET status = 'read' WHERE status IN ('pending', 'delivered');"
            )
            return cur.rowcount

    def get_pending_for_companion(self) -> dict[str, Any]:
        """Evaluate due items and return pending notifications + sound setting for Windows Companion."""
        prefs = self.get_preferences()
        if not prefs["enabled"] or not prefs["windows_enabled"]:
            return {"sound_enabled": prefs["sound_enabled"], "notifications": []}

        self.evaluate_due_notifications()
        pending = self.list_notifications(status="pending", limit=20)
        return {
            "sound_enabled": prefs["sound_enabled"],
            "notifications": pending,
        }

    def ack_companion_delivery(self, notification_ids: list[str], delivered_via: str = "windows") -> int:
        now_iso = utc_now_iso()
        if not notification_ids:
            return 0
        ph = ",".join("?" for _ in notification_ids)
        with self.db.transaction() as conn:
            cur = conn.execute(
                f"""
                UPDATE notifications_queue
                SET status = 'delivered', delivered_via = ?, delivered_at = COALESCE(delivered_at, ?)
                WHERE id IN ({ph}) AND status = 'pending';
                """,
                [delivered_via, now_iso, *notification_ids],
            )
            return cur.rowcount
