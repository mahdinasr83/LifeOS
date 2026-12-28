"""Pydantic response schemas for /api/system endpoints."""

from __future__ import annotations

from pydantic import BaseModel


class MigrationRecordSchema(BaseModel):
    version: int
    name: str
    checksum: str
    applied_at: str


class SystemHealthResponse(BaseModel):
    status: str
    app_name: str
    app_version: str
    environment: str
    demo_mode: bool
    database_connected: bool
    schema_version: int
    utc_now: str
    current_date: dict


class SystemVersionResponse(BaseModel):
    app_name: str
    app_version: str
    schema_version: int
    min_supported_schema_version: int
    applied_migrations: list[MigrationRecordSchema]
