"""API router for /api/ai endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from backend.modules.ai.schemas import (
    AIApiKeyUpdateRequest,
    AIChatRequest,
    AIConfigUpdateRequest,
    AINLParseRequest,
    AIPreviewRequest,
    AIProfileUpdateRequest,
    AISuggestionDecisionRequest,
)
from backend.modules.ai.service import AIService
from backend.modules.auth.dependencies import require_active_session

router = APIRouter(
    prefix="/api/ai",
    tags=["AI Assistant"],
    dependencies=[Depends(require_active_session)],
)


def _get_service(request: Request) -> AIService:
    return AIService(
        request.app.state.db,
        request.app.state.vault,
        client_factory=getattr(request.app.state, "ai_client_factory", None),
    )


@router.get("/config")
def get_ai_config(request: Request) -> dict:
    return _get_service(request).get_config()


@router.put("/config")
def update_ai_config(payload: AIConfigUpdateRequest, request: Request) -> dict:
    return _get_service(request).update_config(payload)


@router.put("/api-key")
def set_ai_api_key(payload: AIApiKeyUpdateRequest, request: Request) -> dict:
    return _get_service(request).set_api_key(payload)


@router.delete("/api-key")
def delete_ai_api_key(request: Request) -> dict:
    return _get_service(request).delete_api_key()


@router.get("/profile")
def get_ai_profile(request: Request) -> dict:
    return _get_service(request).get_profile()


@router.put("/profile")
def update_ai_profile(payload: AIProfileUpdateRequest, request: Request) -> dict:
    return _get_service(request).update_profile(payload)


@router.post("/preview")
def preview_ai_payload(payload: AIPreviewRequest, request: Request) -> dict:
    return _get_service(request).preview_request(payload)


@router.post("/chat")
def ai_chat(payload: AIChatRequest, request: Request) -> dict:
    return _get_service(request).chat(payload)


@router.post("/test")
def ai_test_connection(request: Request) -> dict:
    return _get_service(request).test_connection()


@router.post("/parse-nl")
def ai_parse_nl(payload: AINLParseRequest, request: Request) -> dict:
    return _get_service(request).parse_natural_language(payload)


@router.get("/suggestions")
def list_ai_suggestions(
    request: Request,
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict]:
    return _get_service(request).list_suggestions(status=status, limit=limit)


@router.post("/suggestions/{suggestion_id}/approve")
def approve_ai_suggestion(
    suggestion_id: str,
    request: Request,
    payload: AISuggestionDecisionRequest | None = None,
) -> dict:
    return _get_service(request).approve_suggestion(suggestion_id, payload)


@router.post("/suggestions/{suggestion_id}/reject")
def reject_ai_suggestion(suggestion_id: str, request: Request) -> dict:
    return _get_service(request).reject_suggestion(suggestion_id)


@router.get("/history")
def list_ai_history(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
) -> dict:
    return _get_service(request).list_history(limit=limit)
