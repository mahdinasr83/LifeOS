"""Pydantic schemas for /api/projects endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

ProjectMode = Literal["simple", "advanced"]
ProjectStatus = Literal["planning", "active", "on_hold", "completed", "archived"]
ProjectPriority = Literal["low", "medium", "high", "urgent"]


class ProjectMilestoneInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=1000)
    due_date_utc: str | None = None
    sort_order: int = Field(default=0, ge=0, le=9999)


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=4000)
    category_id: str | None = None
    goal_id: str | None = None
    mode: ProjectMode = "simple"
    start_date_utc: str | None = None
    end_date_utc: str | None = None
    status: ProjectStatus = "active"
    priority: ProjectPriority = "medium"
    progress: float = Field(default=0.0, ge=0.0, le=100.0)
    milestones: list[ProjectMilestoneInput] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Project name cannot be empty.")
        return cleaned


class ProjectUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    category_id: str | None = None
    goal_id: str | None = None
    mode: ProjectMode | None = None
    start_date_utc: str | None = None
    end_date_utc: str | None = None
    status: ProjectStatus | None = None
    priority: ProjectPriority | None = None
    progress: float | None = Field(default=None, ge=0.0, le=100.0)
