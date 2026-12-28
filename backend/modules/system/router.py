"""API router for /api/system endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel

from backend.modules.auth.dependencies import require_active_session
from backend.modules.auth.service import AuthenticatedSession
from backend.modules.system.schemas import SystemHealthResponse, SystemVersionResponse
from backend.modules.system.service import SystemService
from companion.startup import get_startup_status, set_startup_enabled

router = APIRouter(prefix="/api/system", tags=["System"])


class CompanionStartupToggleRequest(BaseModel):
    enabled: bool


def _get_service(request: Request) -> SystemService:
    return SystemService(
        settings=request.app.state.settings,
        db=request.app.state.db,
    )


@router.get("/health", response_model=SystemHealthResponse)
def system_health(request: Request) -> dict:
    """Return service health, DB status, schema version, and current Tehran dual date."""
    return _get_service(request).get_health()


@router.get("/version", response_model=SystemVersionResponse)
def system_version(request: Request) -> dict:
    """Return semantic version and applied database migrations."""
    return _get_service(request).get_version_info()


@router.get("/calendar/convert")
def convert_calendar(
    request: Request,
    gregorian: str | None = Query(default=None, description="Gregorian date (YYYY-MM-DD)"),
    jalali: str | None = Query(default=None, description="Jalali date (YYYY/MM/DD)"),
) -> dict:
    """Convert between Jalali and Gregorian dates and return full dual-calendar metadata."""
    return _get_service(request).convert_calendar_date(gregorian=gregorian, jalali=jalali)


@router.get("/companion/startup")
def companion_startup_status(
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    """Return Windows Companion auto-start registration status."""
    return get_startup_status()


@router.put("/companion/startup")
def toggle_companion_startup(
    payload: CompanionStartupToggleRequest,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    """Enable or disable Windows Companion auto-start on user login."""
    return set_startup_enabled(payload.enabled)


@router.get("/diagnostics")
def system_diagnostics(
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    """Return safe local database size and entity count diagnostics."""
    return _get_service(request).get_diagnostics()
