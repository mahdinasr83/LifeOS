"""FastAPI dependencies enforcing authentication, auto-lock, localhost Origin, and CSRF."""

from __future__ import annotations

from urllib.parse import urlparse

from fastapi import Request

from backend.config import LOOPBACK_HOSTS
from backend.core.exceptions import AuthenticationError, AuthorizationError
from backend.modules.auth.service import SESSION_COOKIE_NAME, AuthService, AuthenticatedSession

MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def verify_localhost_origin(request: Request) -> None:
    """Reject cross-site browser requests whose Origin/Referer is not loopback."""
    origin = request.headers.get("origin")
    if origin:
        parsed = urlparse(origin)
        host = (parsed.hostname or "").lower()
        if host not in LOOPBACK_HOSTS:
            raise AuthorizationError("Cross-origin requests are not allowed.", code="origin_forbidden")
        return

    referer = request.headers.get("referer")
    if referer:
        parsed = urlparse(referer)
        host = (parsed.hostname or "").lower()
        if host not in LOOPBACK_HOSTS:
            raise AuthorizationError("Cross-site referer is not allowed.", code="origin_forbidden")


def get_auth_service(request: Request) -> AuthService:
    return AuthService(request.app.state.db)


def require_session_allow_locked(request: Request) -> AuthenticatedSession:
    """Resolve authenticated session (even if locked) and enforce CSRF on mutations."""
    if request.method in MUTATING_METHODS:
        verify_localhost_origin(request)

    service = get_auth_service(request)
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    session = service.resolve_session(raw_token, touch_activity=False, enforce_unlocked=False)
    if session is None:
        raise AuthenticationError("Authentication required.", code="unauthorized")

    if request.method in MUTATING_METHODS:
        service.assert_csrf(session, request.headers.get("x-csrf-token"))
    return session


def require_active_session(request: Request) -> AuthenticatedSession:
    """Require an authenticated, unlocked session and validate CSRF on mutations."""
    if request.method in MUTATING_METHODS:
        verify_localhost_origin(request)

    service = get_auth_service(request)
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    is_mutation = request.method in MUTATING_METHODS
    session = service.resolve_session(
        raw_token,
        touch_activity=not is_mutation,
        enforce_unlocked=True,
    )
    if session is None:
        raise AuthenticationError("Authentication required.", code="unauthorized")

    if is_mutation:
        service.assert_csrf(session, request.headers.get("x-csrf-token"))
        service.touch_session_activity(session.session_id)
    return session
