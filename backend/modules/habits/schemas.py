"""Pydantic schemas for /api/habits and /api/habit-logs."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

HabitType = Literal["simple", "quantified"]
HabitFrequency = Literal["daily", "weekly"]

HHMM_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
DATE_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class HabitCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=1000)
    category_id: str | None = None
    habit_type: HabitType = "simple"
    unit: str = Field(default="", max_length=40)
    target_value: float = Field(default=1.0, gt=0.0, le=100000.0)
    frequency: HabitFrequency = "daily"
    target_days_per_week: int = Field(default=7, ge=1, le=7)
    reminder_time_local: str | None = None
    is_active: bool = True

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Habit title cannot be empty.")
        return cleaned

    @field_validator("reminder_time_local")
    @classmethod
    def check_hhmm(cls, value: str | None) -> str | None:
        if not value:
            return None
        v = value.strip()
        if not HHMM_RE.match(v):
            raise ValueError("reminder_time_local must be HH:MM.")
        return v


class HabitUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    category_id: str | None = None
    habit_type: HabitType | None = None
    unit: str | None = Field(default=None, max_length=40)
    target_value: float | None = Field(default=None, gt=0.0, le=100000.0)
    frequency: HabitFrequency | None = None
    target_days_per_week: int | None = Field(default=None, ge=1, le=7)
    reminder_time_local: str | None = None
    is_active: bool | None = None

    @field_validator("reminder_time_local")
    @classmethod
    def check_hhmm(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        v = value.strip()
        if not HHMM_RE.match(v):
            raise ValueError("reminder_time_local must be HH:MM.")
        return v


class HabitLogUpsertRequest(BaseModel):
    habit_id: str = Field(min_length=1)
    log_date_local: str | None = None
    completed: bool | None = None
    value: float | None = Field(default=None, ge=0.0, le=1000000.0)
    note: str = Field(default="", max_length=500)

    @field_validator("log_date_local")
    @classmethod
    def check_date(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        v = value.strip()
        if not DATE_ISO_RE.match(v):
            raise ValueError("log_date_local must be YYYY-MM-DD.")
        return v
