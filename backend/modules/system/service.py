"""Service layer for system diagnostics, versioning, and calendar conversion."""

from __future__ import annotations

from datetime import date

from backend.config import Settings
from backend.core.database import DatabaseManager, utc_now_iso
from backend.core.exceptions import ValidationError
from backend.core.jalali import dual_date_info, parse_jalali_str
from backend.core.migrations import get_applied_migrations, get_schema_version
from backend.core.timezone import now_in_timezone
from backend.version import MIN_SUPPORTED_SCHEMA_VERSION


class SystemService:
    """Provides system diagnostics, database version status, and calendar helpers."""

    def __init__(self, settings: Settings, db: DatabaseManager) -> None:
        self.settings = settings
        self.db = db

    def get_health(self) -> dict:
        db_ok = False
        schema_ver = 0
        try:
            with self.db.connection() as conn:
                conn.execute("SELECT 1;").fetchone()
                db_ok = True
            schema_ver = get_schema_version(self.db)
        except Exception:
            db_ok = False

        local_now = now_in_timezone(self.settings.default_timezone)
        return {
            "status": "ok" if db_ok else "degraded",
            "app_name": self.settings.app_name,
            "app_version": self.settings.app_version,
            "environment": self.settings.env,
            "demo_mode": self.settings.demo_mode,
            "database_connected": db_ok,
            "schema_version": schema_ver,
            "utc_now": utc_now_iso(),
            "current_date": dual_date_info(local_now, self.settings.default_timezone),
        }

    def get_version_info(self) -> dict:
        schema_ver = get_schema_version(self.db)
        applied = get_applied_migrations(self.db)
        return {
            "app_name": self.settings.app_name,
            "app_version": self.settings.app_version,
            "schema_version": schema_ver,
            "min_supported_schema_version": MIN_SUPPORTED_SCHEMA_VERSION,
            "applied_migrations": applied,
        }

    def convert_calendar_date(
        self,
        *,
        gregorian: str | None = None,
        jalali: str | None = None,
    ) -> dict:
        if bool(gregorian) == bool(jalali):
            raise ValidationError(
                "Provide exactly one of 'gregorian' (YYYY-MM-DD) or 'jalali' (YYYY/MM/DD)."
            )

        if gregorian:
            try:
                g_date = date.fromisoformat(gregorian.strip())
            except ValueError as exc:
                raise ValidationError(
                    f"Invalid Gregorian date '{gregorian}'. Expected YYYY-MM-DD."
                ) from exc
        else:
            assert jalali is not None
            g_date = parse_jalali_str(jalali).to_gregorian()

        return dual_date_info(g_date, self.settings.default_timezone)

    def get_diagnostics(self) -> dict:
        """Return safe non-sensitive local diagnostics for system maintenance."""
        db_size = self.db.db_path.stat().st_size if self.db.db_path.exists() else 0
        with self.db.connection() as conn:
            tasks_cnt = conn.execute("SELECT COUNT(*) FROM tasks;").fetchone()[0]
            goals_cnt = conn.execute("SELECT COUNT(*) FROM goals;").fetchone()[0]
            projects_cnt = conn.execute("SELECT COUNT(*) FROM projects;").fetchone()[0]
            habits_cnt = conn.execute("SELECT COUNT(*) FROM habits;").fetchone()[0]
            notes_cnt = conn.execute("SELECT COUNT(*) FROM notes;").fetchone()[0]
            backups_cnt = conn.execute("SELECT COUNT(*) FROM backup_history;").fetchone()[0]
        return {
            "app_version": self.settings.app_version,
            "schema_version": get_schema_version(self.db),
            "demo_mode": self.settings.demo_mode,
            "db_size_bytes": db_size,
            "counts": {
                "tasks": tasks_cnt,
                "goals": goals_cnt,
                "projects": projects_cnt,
                "habits": habits_cnt,
                "notes": notes_cnt,
                "backups": backups_cnt,
            },
        }
