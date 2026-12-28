"""Pydantic schemas for /api/ai endpoints."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

AIProviderType = Literal["none", "openai", "anthropic", "gemini", "ollama", "custom"]
AIActionType = Literal[
    "chat",
    "daily_plan",
    "weekly_plan",
    "reschedule_missed",
    "detect_unrealistic",
    "goals_analysis",
    "projects_analysis",
    "habits_analysis",
    "report",
    "nl_parse",
    "task_breakdown",
    "inbox_triage",
]


class AIDataScopes(BaseModel):
    include_tasks: bool = True
    include_goals: bool = True
    include_projects: bool = True
    include_habits: bool = True
    include_notes: bool = False
    include_calendar: bool = True
    include_analytics: bool = True


class AIConfigUpdateRequest(BaseModel):
    enabled: bool | None = None
    provider: AIProviderType | None = None
    model: str | None = Field(default=None, max_length=120)
    base_url: str | None = Field(default=None, max_length=300)
    daily_request_limit: int | None = Field(default=None, ge=1, le=5000)
    monthly_budget_usd: float | None = Field(default=None, ge=0.0, le=10000.0)
    data_scopes: AIDataScopes | None = None


class AIApiKeyUpdateRequest(BaseModel):
    api_key: str = Field(min_length=1, max_length=500)

    @field_validator("api_key")
    @classmethod
    def strip_key(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("API key cannot be empty.")
        return cleaned


class AIProfileUpdateRequest(BaseModel):
    long_term_goals_summary: str | None = Field(default=None, max_length=4000)
    time_constraints_summary: str | None = Field(default=None, max_length=4000)
    scheduling_preferences: dict[str, Any] | None = None
    performance_patterns: dict[str, Any] | None = None
    personal_priorities: dict[str, Any] | None = None
    allowed_categories: list[str] | None = None


class AIPreviewRequest(BaseModel):
    action_type: AIActionType = "chat"
    user_message: str = Field(default="", max_length=4000)
    task_id: str | None = None
    target_date_local: str | None = None


class AIChatRequest(BaseModel):
    message: str = Field(default="", max_length=4000)
    action_type: AIActionType = "chat"
    task_id: str | None = None
    target_date_local: str | None = None
    preview_confirmed: bool = True


class AINLParseRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    target_hint: Literal["auto", "task", "event", "note"] = "auto"

    @field_validator("text")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Input text cannot be empty.")
        return cleaned


class AISuggestionDecisionRequest(BaseModel):
    edits: dict[str, Any] | None = None
