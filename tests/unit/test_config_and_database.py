"""Unit tests for configuration isolation, loopback security, and SQLite transaction safety."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError as PydanticValidationError

from backend.config import Settings
from backend.core.database import DatabaseManager
from backend.core.exceptions import ValidationError
from backend.seeds.demo_data import assert_demo_mode


@pytest.mark.parametrize("bad_host", ["0.0.0.0", "192.168.1.10", "example.com"])
def test_non_loopback_host_rejected(bad_host: str, tmp_path: Path) -> None:
    with pytest.raises(PydanticValidationError):
        Settings(host=bad_host, data_dir=tmp_path)


@pytest.mark.parametrize("ok_host", ["127.0.0.1", "localhost", "::1"])
def test_loopback_hosts_accepted(ok_host: str, tmp_path: Path) -> None:
    settings = Settings(host=ok_host, data_dir=tmp_path)
    assert settings.host == ok_host


def test_demo_mode_uses_separate_directory(tmp_path: Path) -> None:
    prod_settings = Settings(env="production", demo_mode=False, data_dir=tmp_path)
    demo_settings = Settings(env="production", demo_mode=True, data_dir=tmp_path)

    assert prod_settings.effective_data_dir != demo_settings.effective_data_dir
    assert prod_settings.effective_db_path != demo_settings.effective_db_path
    assert demo_settings.effective_data_dir == tmp_path / "demo"

    with pytest.raises(ValidationError):
        assert_demo_mode(prod_settings)
    assert_demo_mode(demo_settings)


def test_database_pragmas_and_transaction_rollback(db_manager: DatabaseManager) -> None:
    with db_manager.connection() as conn:
        fk_enabled = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        assert fk_enabled == 1
        assert str(journal_mode).lower() == "wal"

        conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT NOT NULL);")

    # Verify rollback on exception
    with pytest.raises(RuntimeError):
        with db_manager.transaction() as tx_conn:
            tx_conn.execute("INSERT INTO items (id, name) VALUES (1, 'should_rollback');")
            raise RuntimeError("boom")

    with db_manager.connection() as conn:
        count = conn.execute("SELECT COUNT(*) FROM items;").fetchone()[0]
        assert count == 0

    # Verify commit on success and inner savepoint rollback
    with db_manager.transaction() as outer:
        outer.execute("INSERT INTO items (id, name) VALUES (1, 'persisted');")
        with pytest.raises(ValueError):
            with db_manager.transaction(outer) as inner:
                inner.execute("INSERT INTO items (id, name) VALUES (2, 'inner_fail');")
                raise ValueError("inner failure")

    with db_manager.connection() as conn:
        rows = conn.execute("SELECT id, name FROM items ORDER BY id;").fetchall()
        assert [(r["id"], r["name"]) for r in rows] == [(1, "persisted")]
