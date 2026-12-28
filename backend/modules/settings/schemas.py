"""Pydantic schemas for typed settings validation and responses."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from backend.core.timezone import LIFEOS_WEEK_ORDER, resolve_timezone
from backend.modules.ai.schemas import AIDataScopes, AIProviderType

HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

VALID_MENU_IDS: tuple[str, ...] = (
    "dashboard",
    "calendar",
    "tasks",
    "goals",
    "projects",
    "habits",
    "notes",
    "inbox",
    "analytics",
    "ai",
    "settings",
)


class MenuItemConfig(BaseModel):
    id: str
    visible: bool = True
    order: int = Field(ge=1, le=50)

    @field_validator("id")
    @classmethod
    def validate_menu_id(cls, value: str) -> str:
        if value not in VALID_MENU_IDS:
            raise ValueError(f"Unknown menu item id '{value}'.")
        return value


class GeneralSettings(BaseModel):
    language: Literal["fa", "en"] = "fa"
    timezone: str = "Asia/Tehran"
    calendar: Literal["jalali", "gregorian"] = "jalali"
    week_start: Literal["saturday", "sunday", "monday"] = "saturday"
    date_format: Literal["YYYY/MM/DD", "YYYY-MM-DD", "DD/MM/YYYY"] = "YYYY/MM/DD"
    time_format: Literal["24h", "12h"] = "24h"

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: str) -> str:
        resolve_timezone(value)
        return value


class AppearanceSettings(BaseModel):
    theme: Literal["light", "dark"] = "light"
    primary_color: str = "#2563eb"
    font_size: Literal["small", "medium", "large"] = "medium"
    menu_items: list[MenuItemConfig] = Field(default_factory=list)

    @field_validator("primary_color")
    @classmethod
    def check_hex_color(cls, value: str) -> str:
        if not HEX_COLOR_RE.match(value):
            raise ValueError("primary_color must be a 6-digit hex color like #2563eb.")
        return value.lower()


class ScheduleSettings(BaseModel):
    daily_energy_default: Literal["low", "medium", "high"] = "medium"


class NotificationSettings(BaseModel):
    enabled: bool = True
    sound_enabled: bool = True
    weekly_review_day: Literal[
        "saturday", "sunday", "monday", "tuesday", "wednesday", "thursday", "friday"
    ] = "friday"


class ReportSettings(BaseModel):
    daily_enabled: bool = True
    weekly_enabled: bool = True
    monthly_enabled: bool = True


class SecuritySettings(BaseModel):
    auto_lock_minutes: int = Field(default=15, ge=0, le=1440)


class BackupSettings(BaseModel):
    auto_enabled: bool = False
    keep_versions: int = Field(default=10, ge=1, le=100)


class AISettings(BaseModel):
    enabled: bool = False
    provider: AIProviderType = "none"
    model: str = ""
    base_url: str = ""
    daily_request_limit: int = Field(default=50, ge=1, le=5000)
    monthly_budget_usd: float = Field(default=10.0, ge=0.0, le=10000.0)
    data_scopes: AIDataScopes = Field(default_factory=AIDataScopes)


class SettingsPayload(BaseModel):
    general: GeneralSettings
    appearance: AppearanceSettings
    schedule: ScheduleSettings
    notifications: NotificationSettings
    reports: ReportSettings
    security: SecuritySettings
    backup: BackupSettings
    ai: AISettings = Field(default_factory=AISettings)


class SettingsPatchRequest(BaseModel):
    general: dict | None = None
    appearance: dict | None = None
    schedule: dict | None = None
    notifications: dict | None = None
    reports: dict | None = None
    security: dict | None = None
    backup: dict | None = None
    ai: dict | None = None


class MenuUpdateRequest(BaseModel):
    menu_items: list[MenuItemConfig]

    @field_validator("menu_items")
    @classmethod
    def check_menu_complete(cls, items: list[MenuItemConfig]) -> list[MenuItemConfig]:
        ids = [item.id for item in items]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate menu item IDs are not allowed.")
        if set(ids) != set(VALID_MENU_IDS):
            raise ValueError("Menu configuration must include all 11 navigation sections.")
        # Normalize settings item visibility so user cannot lock themselves out of settings
        normalized: list[MenuItemConfig] = []
        for idx, item in enumerate(sorted(items, key=lambda x: x.order), start=1):
            visible = True if item.id == "settings" else item.visible
            normalized.append(MenuItemConfig(id=item.id, visible=visible, order=idx))
        return normalized


class UIPreferencesResponse(BaseModel):
    language: Literal["fa", "en"]
    direction: Literal["rtl", "ltr"]
    timezone: str
    calendar: Literal["jalali", "gregorian"]
    week_start: Literal["saturday", "sunday", "monday"]
    theme: Literal["light", "dark"]
    primary_color: str
    font_size: Literal["small", "medium", "large"]
