"""API routers for /api/reports, /api/weekly-reviews, and /api/achievements."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from backend.modules.analytics.service import AnalyticsService
from backend.modules.auth.dependencies import require_active_session
from backend.modules.auth.service import AuthenticatedSession

reports_router = APIRouter(prefix="/api/reports", tags=["Reports & Analytics"])
weekly_reviews_router = APIRouter(prefix="/api/weekly-reviews", tags=["Weekly Reviews"])
achievements_router = APIRouter(prefix="/api/achievements", tags=["Achievements"])


class WeeklyReviewUpdateRequest(BaseModel):
    current_step: int | None = Field(default=None, ge=1, le=9)
    adjustments_note: str | None = Field(default=None, max_length=5000)
    summary_notes: str | None = Field(default=None, max_length=5000)


class WeeklyReviewConfirmRequest(BaseModel):
    summary_notes: str | None = Field(default=None, max_length=5000)


def _get_service(request: Request) -> AnalyticsService:
    return AnalyticsService(request.app.state.db)


@reports_router.get("/overview")
def get_reports_overview(
    request: Request,
    period: Literal["daily", "weekly", "monthly"] = Query(default="weekly"),
    anchor_date: str | None = Query(default=None),
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).get_overview(period=period, anchor_date_str=anchor_date)


@reports_router.get("/periodic")
def get_periodic_report(
    request: Request,
    report_type: Literal["daily", "weekly", "monthly"] = Query(default="weekly"),
    anchor_date: str | None = Query(default=None),
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).get_periodic_report(
        report_type=report_type, anchor_date_str=anchor_date
    )


@weekly_reviews_router.get("")
def list_weekly_reviews(
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).list_weekly_reviews()


@weekly_reviews_router.post("/start", status_code=201)
def start_weekly_review(
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).start_or_get_current_review()


@weekly_reviews_router.patch("/{review_id}")
def update_weekly_review(
    review_id: str,
    payload: WeeklyReviewUpdateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).update_weekly_review(
        review_id,
        current_step=payload.current_step,
        adjustments_note=payload.adjustments_note,
        summary_notes=payload.summary_notes,
    )


@weekly_reviews_router.post("/{review_id}/confirm")
def confirm_weekly_review(
    review_id: str,
    request: Request,
    payload: WeeklyReviewConfirmRequest | None = None,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).confirm_weekly_review(
        review_id, summary_notes=payload.summary_notes if payload else None
    )


@achievements_router.get("")
def get_achievements(
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).evaluate_achievements()


@achievements_router.post("/evaluate")
def evaluate_achievements(
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).evaluate_achievements()
