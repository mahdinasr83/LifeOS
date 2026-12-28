"""API router for /api/system endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Query, Request

from backend.modules.system.schemas import SystemHealthResponse, SystemVersionResponse
from backend.modules.system.service import SystemService

router = APIRouter(prefix="/api/system", tags=["System"])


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
