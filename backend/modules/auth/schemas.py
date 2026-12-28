"""Pydantic schemas for /api/auth endpoints."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class SetupRequest(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(default="", max_length=80)

    @field_validator("username")
    @classmethod
    def clean_username(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or " " in cleaned:
            raise ValueError("Username cannot be empty or contain spaces.")
        return cleaned


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)


class UnlockRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
    revoke_other_sessions: bool = True


class UserSummary(BaseModel):
    id: str
    username: str
    display_name: str


class AuthStatusResponse(BaseModel):
    is_configured: bool
    authenticated: bool
    is_locked: bool
    username: str | None = None
    display_name: str | None = None
    csrf_token: str | None = None
    auto_lock_minutes: int


class AuthSessionResponse(BaseModel):
    user: UserSummary
    csrf_token: str
    expires_at: str


class SessionInfo(BaseModel):
    id: str
    user_agent: str
    ip_address: str
    is_locked: bool
    is_current: bool
    last_activity_at: str
    expires_at: str
    created_at: str
