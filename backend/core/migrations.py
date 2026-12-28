"""Versioned SQLite schema migration runner with automatic pre-migration backups."""

from __future__ import annotations

import hashlib
import logging
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from backend.core.database import DatabaseManager, new_id, utc_now, utc_now_iso
from backend.core.exceptions import MigrationError

logger = logging.getLogger("lifeos.migrations")

MIGRATION_FILENAME_RE = re.compile(r"^(\d{4})_([a-z0-9_]+)\.sql$")


@dataclass(frozen=True)
class MigrationFile:
    version: int
    name: str
    path: Path
    checksum: str
    sql: str


def _sha256_text(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def split_sql_statements(sql: str) -> list[str]:
    """Split a SQL script into executable statements, respecting quotes and comments."""
    statements: list[str] = []
    buffer: list[str] = []
    in_single_quote = False
    in_double_quote = False
    in_line_comment = False
    in_block_comment = False
    i = 0
    length = len(sql)

    while i < length:
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < length else ""

        if in_line_comment:
            buffer.append(ch)
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue

        if in_block_comment:
            buffer.append(ch)
            if ch == "*" and nxt == "/":
                buffer.append(nxt)
                in_block_comment = False
                i += 2
            else:
                i += 1
            continue

        if not in_single_quote and not in_double_quote:
            if ch == "-" and nxt == "-":
                in_line_comment = True
                buffer.append(ch)
                buffer.append(nxt)
                i += 2
                continue
            if ch == "/" and nxt == "*":
                in_block_comment = True
                buffer.append(ch)
                buffer.append(nxt)
                i += 2
                continue

        if ch == "'" and not in_double_quote:
            if in_single_quote and nxt == "'":
                buffer.append(ch)
                buffer.append(nxt)
                i += 2
                continue
            in_single_quote = not in_single_quote
            buffer.append(ch)
            i += 1
            continue

        if ch == '"' and not in_single_quote:
            if in_double_quote and nxt == '"':
                buffer.append(ch)
                buffer.append(nxt)
                i += 2
                continue
            in_double_quote = not in_double_quote
            buffer.append(ch)
            i += 1
            continue

        if ch == ";" and not in_single_quote and not in_double_quote:
            stmt = "".join(buffer).strip()
            if stmt and not _is_comment_only(stmt):
                statements.append(stmt)
            buffer.clear()
            i += 1
            continue

        buffer.append(ch)
        i += 1

    trailing = "".join(buffer).strip()
    if trailing and not _is_comment_only(trailing):
        statements.append(trailing)

    return statements


def _is_comment_only(statement: str) -> bool:
    """Return True if a SQL chunk contains only whitespace and comments."""
    cleaned_lines: list[str] = []
    in_block = False
    i = 0
    n = len(statement)
    while i < n:
        ch = statement[i]
        nxt = statement[i + 1] if i + 1 < n else ""
        if in_block:
            if ch == "*" and nxt == "/":
                in_block = False
                i += 2
            else:
                i += 1
        elif ch == "-" and nxt == "-":
            newline_idx = statement.find("\n", i)
            if newline_idx == -1:
                break
            i = newline_idx + 1
        elif ch == "/" and nxt == "*":
            in_block = True
            i += 2
        else:
            cleaned_lines.append(ch)
            i += 1
    return not "".join(cleaned_lines).strip()


def discover_migrations(migrations_dir: Path) -> list[MigrationFile]:
    """Load and sort migration files from disk, validating sequential naming."""
    if not migrations_dir.exists():
        raise MigrationError(f"Migrations directory not found: {migrations_dir}")

    migrations: list[MigrationFile] = []
    seen_versions: set[int] = set()

    for path in sorted(migrations_dir.iterdir()):
        if not path.is_file() or path.suffix.lower() != ".sql":
            continue
        match = MIGRATION_FILENAME_RE.match(path.name)
        if not match:
            raise MigrationError(
                f"Invalid migration filename '{path.name}'. Expected NNNN_description.sql."
            )
        version = int(match.group(1))
        name = match.group(2)
        if version in seen_versions:
            raise MigrationError(f"Duplicate migration version {version:04d} found.")
        seen_versions.add(version)
        sql = path.read_text(encoding="utf-8")
        migrations.append(
            MigrationFile(
                version=version,
                name=name,
                path=path,
                checksum=_sha256_text(sql),
                sql=sql,
            )
        )

    migrations.sort(key=lambda m: m.version)
    return migrations


def _ensure_migrations_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            checksum TEXT NOT NULL,
            applied_at TEXT NOT NULL
        );
        """
    )


def get_schema_version(db: DatabaseManager) -> int:
    """Return the highest applied schema version, or 0 if uninitialized."""
    if not db.db_path.exists():
        return 0
    with db.connection() as conn:
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_migrations';"
        ).fetchone()
        if row is None:
            return 0
        ver_row = conn.execute(
            "SELECT COALESCE(MAX(version), 0) AS current_version FROM schema_migrations;"
        ).fetchone()
        return int(ver_row["current_version"]) if ver_row else 0


def get_applied_migrations(db: DatabaseManager) -> list[dict]:
    """Return list of applied migration records."""
    if not db.db_path.exists():
        return []
    with db.connection() as conn:
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_migrations';"
        ).fetchone()
        if row is None:
            return []
        rows = conn.execute(
            "SELECT version, name, checksum, applied_at FROM schema_migrations ORDER BY version ASC;"
        ).fetchall()
        return [dict(r) for r in rows]


def _backup_before_migration(
    db: DatabaseManager,
    backup_dir: Path,
    from_version: int,
    to_version: int,
) -> Path | None:
    """Create a safety snapshot of an existing populated DB before applying new migrations."""
    if not db.db_path.exists() or from_version == 0:
        return None

    timestamp = utc_now().strftime("%Y%m%dT%H%M%SZ")
    backup_file = backup_dir / f"lifeos_pre_v{from_version:04d}_to_v{to_version:04d}_{timestamp}.db"
    db.create_sqlite_backup(backup_file)
    logger.info("Created pre-migration backup at %s", backup_file)
    return backup_file


def _record_pre_migration_backup_history(
    conn: sqlite3.Connection,
    backup_file: Path,
) -> None:
    table_exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='backup_history';"
    ).fetchone()
    if not table_exists or not backup_file.exists():
        return

    file_bytes = backup_file.read_bytes()
    digest = hashlib.sha256(file_bytes).hexdigest()
    conn.execute(
        """
        INSERT INTO backup_history (
            id, backup_type, destination_type, file_path,
            size_bytes, sha256, includes_attachments, status, created_at
        ) VALUES (?, 'pre_migration', 'local', ?, ?, ?, 0, 'verified', ?);
        """,
        (new_id(), str(backup_file), len(file_bytes), digest, utc_now_iso()),
    )


def apply_migrations(
    db: DatabaseManager,
    migrations_dir: Path,
    pre_migration_backup_dir: Path | None = None,
) -> list[int]:
    """Apply all pending migrations atomically and return newly applied version numbers."""
    migrations = discover_migrations(migrations_dir)
    existed_before = db.db_path.exists()

    with db.connection() as conn:
        _ensure_migrations_table(conn)
        applied_rows = conn.execute(
            "SELECT version, name, checksum FROM schema_migrations ORDER BY version ASC;"
        ).fetchall()

    applied_map = {int(r["version"]): dict(r) for r in applied_rows}
    current_version = max(applied_map.keys(), default=0)

    # Verify already-applied migrations have not been altered silently.
    pending: list[MigrationFile] = []
    for mig in migrations:
        if mig.version in applied_map:
            recorded = applied_map[mig.version]
            if recorded["checksum"] != mig.checksum:
                raise MigrationError(
                    f"Checksum mismatch for applied migration {mig.version:04d}_{mig.name}. "
                    "Create a new migration instead of editing an applied one."
                )
        else:
            pending.append(mig)

    if not pending:
        return []

    target_version = pending[-1].version
    backup_file: Path | None = None
    if existed_before and current_version > 0 and pre_migration_backup_dir is not None:
        backup_file = _backup_before_migration(
            db, pre_migration_backup_dir, current_version, target_version
        )

    applied_now: list[int] = []
    for mig in pending:
        statements = split_sql_statements(mig.sql)
        try:
            with db.transaction() as conn:
                _ensure_migrations_table(conn)
                for stmt in statements:
                    conn.execute(stmt)
                conn.execute(
                    """
                    INSERT INTO schema_migrations (version, name, checksum, applied_at)
                    VALUES (?, ?, ?, ?);
                    """,
                    (mig.version, mig.name, mig.checksum, utc_now_iso()),
                )
                if backup_file is not None and mig == pending[-1]:
                    _record_pre_migration_backup_history(conn, backup_file)
            applied_now.append(mig.version)
            logger.info("Applied migration %04d_%s", mig.version, mig.name)
        except Exception as exc:
            raise MigrationError(
                f"Failed applying migration {mig.version:04d}_{mig.name}: {exc}"
            ) from exc

    return applied_now
