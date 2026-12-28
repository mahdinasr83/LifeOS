"""Pydantic schemas for tasks, subtasks, dependencies, reminders, recurrence, and time logs."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

TaskStatus = Literal["pending", "in_progress", "completed"]
TaskPriority = Literal["low", "medium", "high", "urgent"]
EnergyLevel = Literal["low", "medium", "high"]
RecurrenceFrequency = Literal["daily", "weekly", "monthly", "yearly", "interval_days", "custom"]
WeekdayKey = Literal["saturday", "sunday", "monday", "tuesday", "wednesday", "thursday", "friday"]
ReminderChannel = Literal["in_app", "windows", "both"]


class SubtaskCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    sort_order: int = Field(default=0, ge=0, le=9999)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Subtask title cannot be empty.")
        return cleaned


class SubtaskUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    is_completed: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=9999)


class SubtaskResponse(BaseModel):
    id: str
    task_id: str
    title: str
    is_completed: bool
    sort_order: int
    created_at: str
    updated_at: str
    completed_at: str | None = None


class DependencyCreateRequest(BaseModel):
    depends_on_task_id: str = Field(min_length=1)
    dependency_type: Literal["finish_to_start"] = "finish_to_start"


class DependencySummary(BaseModel):
    id: str
    task_id: str
    depends_on_task_id: str
    dependency_type: str
    title: str
    status: TaskStatus
    created_at: str


class ReminderCreateRequest(BaseModel):
    remind_at_utc: str | None = None
    offset_minutes: int | None = Field(default=None, le=0, ge=-525600)
    channel: ReminderChannel = "both"
    sound_enabled: bool = True


class ReminderResponse(BaseModel):
    id: str
    entity_type: str
    entity_id: str
    task_id: str | None = None
    remind_at_utc: str
    offset_minutes: int | None = None
    channel: str
    sound_enabled: bool
    is_sent: bool
    sent_at_utc: str | None = None
    is_dismissed: bool
    created_at: str
    updated_at: str


class RecurrenceRuleUpsertRequest(BaseModel):
    frequency: RecurrenceFrequency
    interval_value: int = Field(default=1, ge=1, le=3650)
    days_of_week: list[WeekdayKey] = Field(default_factory=list)
    day_of_month: int | None = Field(default=None, ge=1, le=31)
    month_of_year: int | None = Field(default=None, ge=1, le=12)
    custom_pattern: dict[str, Any] = Field(default_factory=dict)
    max_occurrences: int | None = Field(default=None, ge=1, le=10000)
    end_date_utc: str | None = None
    is_active: bool = True


class RecurrenceRuleResponse(BaseModel):
    id: str
    task_id: str
    frequency: str
    interval_value: int
    days_of_week: list[str]
    day_of_month: int | None = None
    month_of_year: int | None = None
    custom_pattern: dict[str, Any]
    max_occurrences: int | None = None
    end_date_utc: str | None = None
    occurrences_created: int
    next_occurrence_utc: str | None = None
    is_active: bool
    created_at: str
    updated_at: str


class RecurrenceOccurrenceResponse(BaseModel):
    id: str
    recurrence_rule_id: str
    task_id: str
    occurrence_at_utc: str
    status: str
    completed_at_utc: str | None = None
    notes: str
    created_at: str


class TimeLogCreateRequest(BaseModel):
    started_at_utc: str | None = None
    ended_at_utc: str | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=10080)
    note: str = Field(default="", max_length=500)


class TimeLogResponse(BaseModel):
    id: str
    task_id: str
    started_at_utc: str
    ended_at_utc: str | None = None
    duration_seconds: int
    is_manual: bool
    note: str
    created_at: str
    updated_at: str


class TaskHistoryResponse(BaseModel):
    id: str
    task_id: str
    field_name: str
    old_value: str | None = None
    new_value: str | None = None
    change_source: str
    changed_at: str


class TaskCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    description: str = Field(default="", max_length=5000)
    category_id: str | None = None
    status: TaskStatus = "pending"
    priority: TaskPriority = "medium"
    planned_start_utc: str | None = None
    planned_end_utc: str | None = None
    deadline_utc: str | None = None
    estimated_minutes: int | None = Field(default=None, ge=1, le=10080)
    goal_id: str | None = None
    project_id: str | None = None
    parent_task_id: str | None = None
    energy_level: EnergyLevel | None = None
    tag_names: list[str] = Field(default_factory=list)
    subtasks: list[str] = Field(default_factory=list)
    reminders: list[ReminderCreateRequest] = Field(default_factory=list)
    recurrence: RecurrenceRuleUpsertRequest | None = None

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Task title cannot be empty.")
        return cleaned


class TaskUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    description: str | None = Field(default=None, max_length=5000)
    category_id: str | None = None
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    planned_start_utc: str | None = None
    planned_end_utc: str | None = None
    deadline_utc: str | None = None
    estimated_minutes: int | None = Field(default=None, ge=1, le=10080)
    goal_id: str | None = None
    project_id: str | None = None
    parent_task_id: str | None = None
    energy_level: EnergyLevel | None = None
    is_archived: bool | None = None
    sort_order: int | None = None
    tag_names: list[str] | None = None
    allow_incomplete_dependencies: bool = False


class TaskResponse(BaseModel):
    id: str
    title: str
    description: str
    category_id: str | None = None
    category_name: str | None = None
    category_color: str | None = None
    status: TaskStatus
    is_overdue: bool
    is_blocked: bool
    priority: TaskPriority
    planned_start_utc: str | None = None
    planned_end_utc: str | None = None
    deadline_utc: str | None = None
    estimated_minutes: int | None = None
    actual_minutes: int
    goal_id: str | None = None
    project_id: str | None = None
    parent_task_id: str | None = None
    energy_level: EnergyLevel | None = None
    is_archived: bool
    sort_order: int
    tags: list[dict[str, str]]
    subtasks: list[SubtaskResponse]
    subtask_summary: dict[str, int]
    blocked_by: list[DependencySummary]
    blocking: list[DependencySummary]
    reminders: list[ReminderResponse]
    recurrence_rule: RecurrenceRuleResponse | None = None
    active_timer: TimeLogResponse | None = None
    created_at: str
    updated_at: str
    completed_at: str | None = None
