"""Pydantic schemas for Calendar, Events, Time Blocks, Availability, and Scheduling."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from backend.core.scheduler_engine import parse_hhmm, time_to_minutes

CalendarViewMode = Literal["day", "week", "month", "agenda"]
AvailabilityType = Literal["busy", "reserved", "flexible"]
AvailabilityKind = Literal["work", "university", "sleep", "rest", "personal", "other"]
WeekdayKey = Literal["saturday", "sunday", "monday", "tuesday", "wednesday", "thursday", "friday"]
EnergyLevel = Literal["low", "medium", "high"]

DATE_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class AvailabilityRuleCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    day_of_week: WeekdayKey
    start_time_local: str
    end_time_local: str
    availability_type: AvailabilityType
    rule_kind: AvailabilityKind = "personal"
    allowed_category_id: str | None = None
    is_active: bool = True

    @field_validator("start_time_local", "end_time_local")
    @classmethod
    def check_hhmm(cls, value: str) -> str:
        t = parse_hhmm(value)
        return f"{t.hour:02d}:{t.minute:02d}"


class AvailabilityRuleUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    day_of_week: WeekdayKey | None = None
    start_time_local: str | None = None
    end_time_local: str | None = None
    availability_type: AvailabilityType | None = None
    rule_kind: AvailabilityKind | None = None
    allowed_category_id: str | None = None
    is_active: bool | None = None

    @field_validator("start_time_local", "end_time_local")
    @classmethod
    def check_hhmm(cls, value: str | None) -> str | None:
        if value is None:
            return None
        t = parse_hhmm(value)
        return f"{t.hour:02d}:{t.minute:02d}"


class AvailabilityExceptionCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    exception_date_local: str
    start_time_local: str
    end_time_local: str
    availability_type: AvailabilityType
    allowed_category_id: str | None = None
    reason: str = Field(default="", max_length=300)

    @field_validator("exception_date_local")
    @classmethod
    def check_date(cls, value: str) -> str:
        if not DATE_ISO_RE.match(value.strip()):
            raise ValueError("exception_date_local must be YYYY-MM-DD.")
        return value.strip()

    @field_validator("start_time_local", "end_time_local")
    @classmethod
    def check_hhmm(cls, value: str) -> str:
        t = parse_hhmm(value)
        return f"{t.hour:02d}:{t.minute:02d}"


class EventCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    category_id: str | None = None
    start_at_utc: str
    end_at_utc: str
    all_day: bool = False
    is_fixed: bool = True
    location: str = Field(default="", max_length=200)


class EventUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    category_id: str | None = None
    start_at_utc: str | None = None
    end_at_utc: str | None = None
    all_day: bool | None = None
    is_fixed: bool | None = None
    location: str | None = Field(default=None, max_length=200)


class TimeBlockCreateRequest(BaseModel):
    task_id: str | None = None
    event_id: str | None = None
    title: str | None = Field(default=None, max_length=200)
    category_id: str | None = None
    start_at_utc: str
    end_at_utc: str
    block_source: Literal["manual", "scheduler", "ai_approved"] = "manual"
    is_locked: bool = False
    allow_overlap_override: bool = False


class TimeBlockUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    category_id: str | None = None
    start_at_utc: str | None = None
    end_at_utc: str | None = None
    is_locked: bool | None = None
    allow_overlap_override: bool = False


class ConflictCheckRequest(BaseModel):
    start_at_utc: str
    end_at_utc: str
    category_id: str | None = None
    ignore_block_id: str | None = None


class ScheduleSuggestRequest(BaseModel):
    task_ids: list[str] | None = None
    horizon_start_utc: str | None = None
    horizon_days: int = Field(default=7, ge=1, le=30)
    daily_energy: EnergyLevel | None = None


class RescheduleMissedRequest(BaseModel):
    horizon_days: int = Field(default=7, ge=1, le=30)
    daily_energy: EnergyLevel | None = None


class ApprovedProposalItem(BaseModel):
    task_id: str
    start_at_utc: str
    end_at_utc: str
    title: str | None = None
    category_id: str | None = None


class ScheduleApplyRequest(BaseModel):
    proposals: list[ApprovedProposalItem] = Field(min_length=1)
    source: Literal["scheduler", "ai_approved"] = "scheduler"


def validate_time_range_hhmm(start_hhmm: str, end_hhmm: str) -> None:
    if time_to_minutes(parse_hhmm(end_hhmm)) <= time_to_minutes(parse_hhmm(start_hhmm)):
        raise ValueError("end_time_local must be strictly after start_time_local.")
