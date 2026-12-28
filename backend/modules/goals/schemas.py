"""Pydantic schemas for /api/goals and /api/milestones."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

GoalHorizon = Literal["short_term", "mid_term", "long_term"]
GoalStatus = Literal["active", "paused", "completed", "archived"]


class GoalMilestoneCreateInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=1000)
    due_date_utc: str | None = None
    weight: float = Field(default=1.0, gt=0.0, le=100.0)
    sort_order: int = Field(default=0, ge=0, le=9999)


class MilestoneCreateRequest(BaseModel):
    goal_id: str | None = None
    project_id: str | None = None
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=1000)
    due_date_utc: str | None = None
    weight: float = Field(default=1.0, gt=0.0, le=100.0)
    sort_order: int = Field(default=0, ge=0, le=9999)


class MilestoneUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    due_date_utc: str | None = None
    is_completed: bool | None = None
    weight: float | None = Field(default=None, gt=0.0, le=100.0)
    sort_order: int | None = Field(default=None, ge=0, le=9999)


class GoalCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=3000)
    horizon: GoalHorizon = "short_term"
    category_id: str | None = None
    parent_goal_id: str | None = None
    start_date_utc: str | None = None
    deadline_utc: str | None = None
    status: GoalStatus = "active"
    manual_progress: float = Field(default=0.0, ge=0.0, le=100.0)
    weight_manual: float = Field(default=0.2, ge=0.0, le=100.0)
    weight_tasks: float = Field(default=0.4, ge=0.0, le=100.0)
    weight_milestones: float = Field(default=0.4, ge=0.0, le=100.0)
    importance_weight: int = Field(default=3, ge=1, le=5)
    milestones: list[GoalMilestoneCreateInput] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Goal title cannot be empty.")
        return cleaned


class GoalUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=3000)
    horizon: GoalHorizon | None = None
    category_id: str | None = None
    parent_goal_id: str | None = None
    start_date_utc: str | None = None
    deadline_utc: str | None = None
    status: GoalStatus | None = None
    manual_progress: float | None = Field(default=None, ge=0.0, le=100.0)
    weight_manual: float | None = Field(default=None, ge=0.0, le=100.0)
    weight_tasks: float | None = Field(default=None, ge=0.0, le=100.0)
    weight_milestones: float | None = Field(default=None, ge=0.0, le=100.0)
    importance_weight: int | None = Field(default=None, ge=1, le=5)
