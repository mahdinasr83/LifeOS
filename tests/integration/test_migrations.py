"""Integration tests for versioned SQL migrations, schema integrity, and pre-migration backups."""

from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

import pytest

from backend.config import Settings
from backend.core.database import DatabaseManager
from backend.core.exceptions import MigrationError
from backend.core.migrations import apply_migrations, get_applied_migrations, get_schema_version

PRD_REQUIRED_TABLES = {
    "users",
    "settings",
    "categories",
    "tasks",
    "subtasks",
    "task_dependencies",
    "tags",
    "task_tags",
    "reminders",
    "recurrence_rules",
    "task_time_logs",
    "goals",
    "goal_milestones",
    "projects",
    "habits",
    "habit_logs",
    "events",
    "availability_rules",
    "availability_exceptions",
    "time_blocks",
    "notes",
    "attachments",
    "inbox_items",
    "ai_profiles",
    "ai_requests",
    "ai_suggestions",
    "weekly_reviews",
    "achievements",
    "backup_history",
}


def test_initial_migrations_create_all_prd_tables_and_defaults(
    isolated_settings: Settings,
    db_manager: DatabaseManager,
) -> None:
    applied = apply_migrations(
        db_manager,
        isolated_settings.migrations_dir,
        pre_migration_backup_dir=isolated_settings.pre_migration_backups_dir,
    )
    assert applied == [1, 2, 3]
    assert get_schema_version(db_manager) == 3

    # Idempotency check
    assert apply_migrations(db_manager, isolated_settings.migrations_dir) == []

    with db_manager.connection() as conn:
        tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table';"
            ).fetchall()
        }
        assert PRD_REQUIRED_TABLES.issubset(tables)
        assert "schema_migrations" in tables
        assert "sessions" in tables
        assert "task_history" in tables
        assert "recurrence_occurrences" in tables
        assert "notifications_queue" in tables

        # Verify 4 default categories (PRD Section 2)
        categories = {
            row["id"]
            for row in conn.execute("SELECT id FROM categories;").fetchall()
        }
        assert categories == {"cat_work", "cat_study", "cat_personal", "cat_projects"}

        # Verify initial Sat-Thu work availability rules (PRD Section 7)
        rules = conn.execute("SELECT day_of_week, start_time_local, end_time_local FROM availability_rules;").fetchall()
        assert len(rules) == 6
        thu = [r for r in rules if r["day_of_week"] == "thursday"][0]
        assert (thu["start_time_local"], thu["end_time_local"]) == ("08:15", "13:00")

        # Verify PRD Section 6: 'overdue' is forbidden as a stored task status
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO tasks (id, title, status, priority, created_at, updated_at)
                VALUES ('t_bad', 'Invalid status test', 'overdue', 'medium', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z');
                """
            )


def test_pre_migration_backup_and_atomic_rollback_on_failure(
    isolated_settings: Settings,
    db_manager: DatabaseManager,
    tmp_path: Path,
) -> None:
    custom_migrations = tmp_path / "custom_migrations"
    shutil.copytree(isolated_settings.migrations_dir, custom_migrations)

    apply_migrations(
        db_manager,
        custom_migrations,
        pre_migration_backup_dir=isolated_settings.pre_migration_backups_dir,
    )

    # Insert user data prior to migration 0003
    with db_manager.transaction() as conn:
        conn.execute(
            """
            INSERT INTO tasks (id, title, status, priority, created_at, updated_at)
            VALUES ('t_keep', 'Preserve across migration', 'pending', 'high', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z');
            """
        )

    # Add a broken migration 0004 (valid statement followed by invalid SQL)
    (custom_migrations / "0004_broken_step.sql").write_text(
        "CREATE TABLE temp_partial (id TEXT PRIMARY KEY);\nINVALID SQL STATEMENT HERE;",
        encoding="utf-8",
    )

    with pytest.raises(MigrationError):
        apply_migrations(
            db_manager,
            custom_migrations,
            pre_migration_backup_dir=isolated_settings.pre_migration_backups_dir,
        )

    # Pre-migration backup must exist
    backups = list(isolated_settings.pre_migration_backups_dir.glob("lifeos_pre_v0003_to_v0004_*.db"))
    assert len(backups) == 1

    # Schema version and existing data must be untouched; partial table rolled back
    assert get_schema_version(db_manager) == 3
    with db_manager.connection() as conn:
        partial_exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='temp_partial';"
        ).fetchone()
        assert partial_exists is None
        task = conn.execute("SELECT title FROM tasks WHERE id='t_keep';").fetchone()
        assert task is not None and task["title"] == "Preserve across migration"

    # Replace 0004 with a valid migration and verify backup_history recording
    (custom_migrations / "0004_add_sample_index.sql").write_text(
        "CREATE INDEX IF NOT EXISTS idx_tasks_priority ON tasks(priority);",
        encoding="utf-8",
    )
    (custom_migrations / "0004_broken_step.sql").unlink()

    applied_now = apply_migrations(
        db_manager,
        custom_migrations,
        pre_migration_backup_dir=isolated_settings.pre_migration_backups_dir,
    )
    assert applied_now == [4]
    assert get_schema_version(db_manager) == 4

    with db_manager.connection() as conn:
        history = conn.execute(
            "SELECT backup_type, status FROM backup_history WHERE backup_type='pre_migration';"
        ).fetchall()
        assert len(history) == 1
        assert history[0]["status"] == "verified"


def test_checksum_tampering_detected(
    isolated_settings: Settings,
    db_manager: DatabaseManager,
    tmp_path: Path,
) -> None:
    custom_migrations = tmp_path / "tamper_migrations"
    shutil.copytree(isolated_settings.migrations_dir, custom_migrations)
    apply_migrations(db_manager, custom_migrations)
    assert len(get_applied_migrations(db_manager)) == 3

    mig2 = custom_migrations / "0002_initial_defaults.sql"
    mig2.write_text(mig2.read_text(encoding="utf-8") + "\n-- edited", encoding="utf-8")

    with pytest.raises(MigrationError, match="Checksum mismatch"):
        apply_migrations(db_manager, custom_migrations)
