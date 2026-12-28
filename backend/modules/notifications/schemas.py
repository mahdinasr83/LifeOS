"""Pydantic schemas for /api/notifications endpoints."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

HHMM_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

NotificationType = Literal[
    "task",
    "event",
    "habit",
    "overdue",
    "daily_summary",
    "conflict",
    "weekly_review",
    "system",
]


class NotificationTypesConfig(BaseModel):
    task: bool = True
    event: bool = True
    habit: bool = True
    overdue: bool = True
    daily_summary: bool = True
    conflict: bool = True
    weekly_review: bool = True


class NotificationPreferencesUpdate(BaseModel):
    enabled: bool | None = None
    sound_enabled: bool | None = None
    windows_enabled: bool | None = None
    in_app_enabled: bool | None = None
    event_lead_minutes: int | None = Field(default=None, ge=0, le=1440)
    daily_summary_time: str | None = None
    weekly_review_day: Literal[
        "saturday", "sunday", "monday", "tuesday", "wednesday", "thursday", "friday"
    ] | None = None
    weekly_review_time: str | None = None
    types: NotificationTypesConfig | None = None

    @field_validator("daily_summary_time", "weekly_review_time")
    @classmethod
    def check_hhmm(cls, value: str | None) -> str | None:
        if value is None:
            return None
        v = value.strip()
        if not HHMM_RE.match(v):
            raise ValueError("Time must be HH:MM.")
        return v


class CompanionAckRequest(BaseModel):
    notification_ids: list[str] = Field(min_length=1)
    delivered_via: Literal["windows", "in_app"] = "windows"
