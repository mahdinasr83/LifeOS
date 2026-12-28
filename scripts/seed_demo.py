"""CLI to seed an isolated demo LifeOS database (never touches real user data)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("LIFEOS_DEMO_MODE", "true")

from backend.config import get_settings, reset_settings_cache
from backend.core.database import DatabaseManager
from backend.core.migrations import apply_migrations
from backend.seeds.demo_data import load_demo_dataset


def main() -> None:
    reset_settings_cache()
    settings = get_settings()
    settings.ensure_directories()
    db = DatabaseManager(settings.effective_db_path)
    apply_migrations(db, settings.migrations_dir, pre_migration_backup_dir=settings.pre_migration_backups_dir)
    counts = load_demo_dataset(db, settings)
    print(f"Seeded isolated demo database at {settings.effective_db_path}: {counts}")


if __name__ == "__main__":
    main()
