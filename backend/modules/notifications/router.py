"""API router for /api/notifications including browser and DPAPI-secured Companion endpoints."""

from __future__ import annotations

import hmac

from fastapi import APIRouter, Depends, Header, Query, Request

from backend.core.exceptions import AuthorizationError
from backend.modules.auth.dependencies import require_active_session
from backend.modules.auth.service import AuthenticatedSession
from backend.modules.notifications.schemas import (
    CompanionAckRequest,
    NotificationPreferencesUpdate,
)
from backend.modules.notifications.service import (
    NotificationService,
    ensure_companion_ipc_token,
)

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


def _get_service(request: Request) -> NotificationService:
    return NotificationService(request.app.state.db)


def require_companion_ipc(
    request: Request,
    x_companion_token: str | None = Header(default=None),
) -> None:
    expected = ensure_companion_ipc_token(request.app.state.vault)
    if not x_companion_token or not hmac.compare_digest(expected, x_companion_token):
        raise AuthorizationError(
            "Invalid or missing Companion IPC token.",
            code="companion_unauthorized",
        )


@router.get("")
def list_notifications(
    request: Request,
    status: str | None = Query(default=None),
    notification_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).list_notifications(
        status=status,
        notification_type=notification_type,
        limit=limit,
    )


@router.post("/evaluate")
def evaluate_notifications(
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    created = _get_service(request).evaluate_due_notifications()
    return {"created_count": len(created), "created": created}


@router.post("/read-all")
def mark_all_notifications_read(
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    count = _get_service(request).mark_all_read()
    return {"updated_count": count}


@router.post("/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).update_status(notification_id, "read", delivered_via="in_app")


@router.post("/{notification_id}/dismiss")
def dismiss_notification(
    notification_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).update_status(notification_id, "dismissed")


@router.get("/preferences")
def get_notification_preferences(
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).get_preferences()


@router.put("/preferences")
def update_notification_preferences(
    payload: NotificationPreferencesUpdate,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).update_preferences(payload)


# --- Localhost DPAPI-secured Companion endpoints (no browser session required) ---
@router.get("/companion/pending")
def companion_pending_notifications(
    request: Request,
    _auth: None = Depends(require_companion_ipc),
) -> dict:
    return _get_service(request).get_pending_for_companion()


@router.post("/companion/ack")
def companion_ack_notifications(
    payload: CompanionAckRequest,
    request: Request,
    _auth: None = Depends(require_companion_ipc),
) -> dict:
    updated = _get_service(request).ack_companion_delivery(
        payload.notification_ids,
        delivered_via=payload.delivered_via,
    )
    return {"acknowledged_count": updated}
