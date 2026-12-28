"""Shared pytest fixtures using isolated temporary directories."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.core.database import DatabaseManager
from backend.main import create_app


@pytest.fixture
def isolated_settings(tmp_path: Path) -> Settings:
    """Create isolated test settings inside pytest tmp_path."""
    settings = Settings(
        env="test",
        demo_mode=False,
        data_dir=tmp_path / "lifeos_data",
    )
    settings.ensure_directories()
    return settings


@pytest.fixture
def db_manager(isolated_settings: Settings) -> DatabaseManager:
    """Provide an isolated DatabaseManager."""
    return DatabaseManager(isolated_settings.effective_db_path)


@pytest.fixture
def client(isolated_settings: Settings):
    """Provide a FastAPI TestClient with lifespan migrations executed in tmp_path."""
    app = create_app(isolated_settings)
    with TestClient(app) as test_client:
        yield test_client
