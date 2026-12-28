"""SQLite database management with strict FK, WAL mode, and transaction boundaries."""

from __future__ import annotations

import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    """Return current UTC timestamp formatted consistently as ISO-8601 Z string."""
    return utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


def new_id() -> str:
    """Generate a collision-free UUIDv4 identifier string."""
    return str(uuid.uuid4())


class DatabaseManager:
    """Manages SQLite connections, PRAGMAs, and atomic transactions."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)

    def ensure_parent_dir(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        """Open a configured SQLite connection with foreign keys and WAL enabled."""
        self.ensure_parent_dir()
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=30.0,
            check_same_thread=False,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        return conn

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Context manager yielding a configured SQLite connection and closing it afterward."""
        conn = self.connect()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def transaction(self, conn: sqlite3.Connection | None = None) -> Iterator[sqlite3.Connection]:
        """Execute operations inside an atomic IMMEDIATE transaction."""
        owns_conn = conn is None
        active_conn = self.connect() if conn is None else conn

        if active_conn.in_transaction:
            # Participate in caller's outer transaction cleanly via savepoint.
            sp_name = f"sp_{uuid.uuid4().hex[:12]}"
            active_conn.execute(f"SAVEPOINT {sp_name};")
            try:
                yield active_conn
            except Exception:
                active_conn.execute(f"ROLLBACK TO SAVEPOINT {sp_name};")
                active_conn.execute(f"RELEASE SAVEPOINT {sp_name};")
                raise
            else:
                active_conn.execute(f"RELEASE SAVEPOINT {sp_name};")
            return

        active_conn.execute("BEGIN IMMEDIATE;")
        try:
            yield active_conn
        except Exception:
            active_conn.execute("ROLLBACK;")
            raise
        else:
            active_conn.execute("COMMIT;")
        finally:
            if owns_conn:
                active_conn.close()

    def create_sqlite_backup(self, target_path: Path) -> Path:
        """Create a consistent hot backup using SQLite's online backup API."""
        target_path = Path(target_path)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as src_conn:
            dst_conn = sqlite3.connect(str(target_path))
            try:
                src_conn.backup(dst_conn)
            finally:
                dst_conn.close()
        return target_path
