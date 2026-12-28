"""API router for /api/settings endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from backend.modules.auth.dependencies import require_active_session
from backend.modules.auth.service import AuthenticatedSession
from backend.modules.settings.schemas import (
    MenuItemConfig,
    MenuUpdateRequest,
    SettingsPatchRequest,
    SettingsPayload,
    UIPreferencesResponse,
)
from backend.modules.settings.service import SettingsService

router = APIRouter(prefix="/api/settings", tags=["Settings"])


def _get_service(request: Request) -> SettingsService:
    return SettingsService(request.app.state.db)


@router.get("/ui", response_model=UIPreferencesResponse)
def get_ui_preferences(request: Request) -> dict:
    """Return non-sensitive UI preferences (theme, language, direction, calendar)."""
    return _get_service(request).get_ui_preferences()


@router.get("", response_model=SettingsPayload)
def get_settings_all(
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    """Return full typed settings grouped by section."""
    return _get_service(request).get_all()


@router.put("", response_model=SettingsPayload)
@router.patch("", response_model=SettingsPayload)
def update_settings(
    payload: SettingsPatchRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    """Update one or more settings sections without affecting user data."""
    return _get_service(request).update_settings(payload)


@router.put("/menu", response_model=list[MenuItemConfig])
def update_menu_layout(
    payload: MenuUpdateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    """Reorder or hide/show main navigation menu items."""
    return _get_service(request).update_menu(payload)
