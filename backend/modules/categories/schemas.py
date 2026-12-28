"""Pydantic schemas for /api/categories endpoints."""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field, field_validator

HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


class CategoryCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    name_en: str = Field(default="", max_length=80)
    slug: str | None = Field(default=None, max_length=80)
    color: str = "#2563eb"
    icon: str = Field(default="folder", max_length=40)
    description: str = Field(default="", max_length=500)
    settings: dict[str, Any] = Field(default_factory=dict)
    sort_order: int = Field(default=10, ge=0, le=999)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Category name cannot be empty.")
        return cleaned

    @field_validator("color")
    @classmethod
    def check_color(cls, value: str) -> str:
        if not HEX_COLOR_RE.match(value):
            raise ValueError("color must be a 6-digit hex code like #2563eb.")
        return value.lower()


class CategoryUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    name_en: str | None = Field(default=None, max_length=80)
    color: str | None = None
    icon: str | None = Field(default=None, max_length=40)
    description: str | None = Field(default=None, max_length=500)
    settings: dict[str, Any] | None = None
    sort_order: int | None = Field(default=None, ge=0, le=999)

    @field_validator("color")
    @classmethod
    def check_color(cls, value: str | None) -> str | None:
        if value is not None and not HEX_COLOR_RE.match(value):
            raise ValueError("color must be a 6-digit hex code like #2563eb.")
        return value.lower() if value else None


class CategoryResponse(BaseModel):
    id: str
    name: str
    name_en: str
    slug: str
    color: str
    icon: str
    description: str
    settings: dict[str, Any]
    is_default: bool
    sort_order: int
    created_at: str
    updated_at: str
