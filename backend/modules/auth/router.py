"""API router for /api/auth endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response

from backend.modules.auth.dependencies import (
    get_auth_service,
    require_active_session,
    require_session_allow_locked,
    verify_localhost_origin,
)
from backend.modules.auth.schemas import (
    AuthSessionResponse,
    AuthStatusResponse,
    ChangePasswordRequest,
    LoginRequest,
    RecoverPasswordRequest,
    RecoveryInfoResponse,
    RegenerateRecoveryKeyRequest,
    SecurityQuestionUpdateRequest,
    SessionInfo,
    SetupRequest,
    UnlockRequest,
    UserSummary,
)
from backend.modules.auth.service import SESSION_COOKIE_NAME, SESSION_TTL_DAYS, AuthenticatedSession

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _set_session_cookie(response: Response, raw_token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=False,  # Localhost HTTP in v1
        path="/",
        max_age=SESSION_TTL_DAYS * 24 * 3600,
    )


def _session_payload(session: AuthenticatedSession, *, recovery_key: str | None = None) -> dict:
    payload = {
        "user": UserSummary(
            id=session.user_id,
            username=session.username,
            display_name=session.display_name,
        ),
        "csrf_token": session.csrf_token,
        "expires_at": session.expires_at,
    }
    if recovery_key is not None:
        payload["recovery_key"] = recovery_key
    return payload


@router.get("/status", response_model=AuthStatusResponse)
def auth_status(request: Request) -> dict:
    service = get_auth_service(request)
    return service.get_status(request.cookies.get(SESSION_COOKIE_NAME))


@router.post("/setup", response_model=AuthSessionResponse, status_code=201)
def setup_account(payload: SetupRequest, request: Request, response: Response) -> dict:
    verify_localhost_origin(request)
    service = get_auth_service(request)
    session, raw_token, recovery_key = service.setup_single_user(
        username=payload.username,
        password=payload.password,
        display_name=payload.display_name,
        security_question=payload.security_question,
        security_answer=payload.security_answer,
        user_agent=request.headers.get("user-agent", ""),
        ip_address=request.client.host if request.client else "127.0.0.1",
    )
    _set_session_cookie(response, raw_token)
    return _session_payload(session, recovery_key=recovery_key)


@router.get("/recovery-info", response_model=RecoveryInfoResponse)
def get_recovery_info(request: Request) -> dict:
    return get_auth_service(request).get_recovery_info()


@router.post("/recover", response_model=AuthSessionResponse)
def recover_password(payload: RecoverPasswordRequest, request: Request, response: Response) -> dict:
    verify_localhost_origin(request)
    service = get_auth_service(request)
    session, raw_token, rotated_key = service.recover_password(
        username=payload.username,
        new_password=payload.new_password,
        recovery_key=payload.recovery_key,
        security_answer=payload.security_answer,
        user_agent=request.headers.get("user-agent", ""),
        ip_address=request.client.host if request.client else "127.0.0.1",
    )
    _set_session_cookie(response, raw_token)
    return _session_payload(session, recovery_key=rotated_key)


@router.post("/recovery-key/regenerate")
def regenerate_recovery_key(
    payload: RegenerateRecoveryKeyRequest,
    request: Request,
    session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    new_key = get_auth_service(request).regenerate_recovery_key(
        session,
        current_password=payload.current_password,
    )
    return {"recovery_key": new_key}


@router.put("/security-question", response_model=RecoveryInfoResponse)
def update_security_question(
    payload: SecurityQuestionUpdateRequest,
    request: Request,
    session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return get_auth_service(request).set_security_question(
        session,
        current_password=payload.current_password,
        security_question=payload.security_question,
        security_answer=payload.security_answer,
    )


@router.post("/login", response_model=AuthSessionResponse)
def login(payload: LoginRequest, request: Request, response: Response) -> dict:
    verify_localhost_origin(request)
    service = get_auth_service(request)
    session, raw_token = service.login(
        username=payload.username,
        password=payload.password,
        user_agent=request.headers.get("user-agent", ""),
        ip_address=request.client.host if request.client else "127.0.0.1",
    )
    _set_session_cookie(response, raw_token)
    return _session_payload(session)


@router.post("/lock")
def lock_session(
    request: Request,
    session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    get_auth_service(request).lock_session(session.session_id)
    return {"status": "locked"}


@router.post("/unlock", response_model=AuthSessionResponse)
def unlock_session(
    payload: UnlockRequest,
    request: Request,
    session: AuthenticatedSession = Depends(require_session_allow_locked),
) -> dict:
    unlocked = get_auth_service(request).unlock_session(session, payload.password)
    return _session_payload(unlocked)


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    session: AuthenticatedSession = Depends(require_session_allow_locked),
) -> dict:
    get_auth_service(request).logout_session(session.session_id)
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"status": "logged_out"}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    get_auth_service(request).change_password(
        session,
        current_password=payload.current_password,
        new_password=payload.new_password,
        revoke_other_sessions=payload.revoke_other_sessions,
    )
    return {"status": "password_updated"}


@router.get("/sessions", response_model=list[SessionInfo])
def list_sessions(
    request: Request,
    session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return get_auth_service(request).list_sessions(session)


@router.delete("/sessions/{session_id}")
def revoke_session(
    session_id: str,
    request: Request,
    session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    get_auth_service(request).revoke_session(session, session_id)
    return {"status": "revoked", "session_id": session_id}
