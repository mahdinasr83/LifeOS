"""Application configuration and isolated directory resolution."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.version import APP_NAME, APP_VERSION

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def default_data_root() -> Path:
    """Resolve the default local-first data directory outside the source tree."""
    env_dir = os.environ.get("LIFEOS_DATA_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()

    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data).resolve() / APP_NAME / "data"

    return Path.home().resolve() / ".lifeos" / "data"


class Settings(BaseSettings):
    """Runtime settings for LifeOS backend."""

    model_config = SettingsConfigDict(
        env_prefix="LIFEOS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = APP_NAME
    app_version: str = APP_VERSION
    env: Literal["development", "production", "test"] = "development"
    demo_mode: bool = False

    # Security: bind strictly to localhost in v1
    host: str = Field(default="127.0.0.1")
    port: int = Field(default=8420, ge=1024, le=65535)

    default_timezone: str = "Asia/Tehran"
    default_language: Literal["fa", "en"] = "fa"
    default_calendar: Literal["jalali", "gregorian"] = "jalali"
    default_week_start: Literal["saturday", "sunday", "monday"] = "saturday"

    data_dir: Path = Field(default_factory=default_data_root)
    db_path: Path | None = None

    @field_validator("host")
    @classmethod
    def validate_loopback_host(cls, value: str) -> str:
        """Enforce localhost-only binding per PRD Section 18."""
        cleaned = value.strip().lower()
        if cleaned not in LOOPBACK_HOSTS:
            raise ValueError(
                f"LifeOS must bind strictly to localhost ({sorted(LOOPBACK_HOSTS)}), got '{value}'."
            )
        return cleaned

    @property
    def effective_data_dir(self) -> Path:
        """Keep demo data strictly separate from real user data."""
        if self.demo_mode:
            return self.data_dir / "demo"
        return self.data_dir

    @property
    def effective_db_path(self) -> Path:
        if self.db_path is not None:
            return self.db_path
        return self.effective_data_dir / "db" / "lifeos.db"

    @property
    def attachments_dir(self) -> Path:
        return self.effective_data_dir / "attachments"

    @property
    def backups_dir(self) -> Path:
        return self.effective_data_dir / "backups"

    @property
    def pre_migration_backups_dir(self) -> Path:
        return self.backups_dir / "pre_migration"

    @property
    def logs_dir(self) -> Path:
        return self.effective_data_dir / "logs"

    @property
    def vault_dir(self) -> Path:
        return self.effective_data_dir / "vault"

    @property
    def migrations_dir(self) -> Path:
        return PROJECT_ROOT / "backend" / "migrations"

    @property
    def frontend_dir(self) -> Path:
        return PROJECT_ROOT / "frontend"

    def ensure_directories(self) -> None:
        """Create required runtime directories if they do not exist."""
        for directory in (
            self.effective_data_dir,
            self.effective_db_path.parent,
            self.attachments_dir,
            self.backups_dir,
            self.pre_migration_backups_dir,
            self.logs_dir,
            self.vault_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings instance."""
    return Settings()


def reset_settings_cache() -> None:
    """Clear settings cache (used in tests when env vars change)."""
    get_settings.cache_clear()
