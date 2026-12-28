"""API router for /api/categories endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from backend.modules.auth.dependencies import require_active_session
from backend.modules.auth.service import AuthenticatedSession
from backend.modules.categories.schemas import (
    CategoryCreateRequest,
    CategoryResponse,
    CategoryUpdateRequest,
)
from backend.modules.categories.service import CategoryService

router = APIRouter(prefix="/api/categories", tags=["Categories"])


def _get_service(request: Request) -> CategoryService:
    return CategoryService(request.app.state.db)


@router.get("", response_model=list[CategoryResponse])
def list_categories(
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).list_categories()


@router.post("", response_model=CategoryResponse, status_code=201)
def create_category(
    payload: CategoryCreateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).create_category(payload)


@router.get("/{category_id}", response_model=CategoryResponse)
def get_category(
    category_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).get_category(category_id)


@router.put("/{category_id}", response_model=CategoryResponse)
@router.patch("/{category_id}", response_model=CategoryResponse)
def update_category(
    category_id: str,
    payload: CategoryUpdateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).update_category(category_id, payload)


@router.delete("/{category_id}")
def delete_category(
    category_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    _get_service(request).delete_category(category_id)
    return {"status": "deleted", "id": category_id}
