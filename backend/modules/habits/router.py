"""API routers for /api/habits and /api/habit-logs."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from backend.modules.auth.dependencies import require_active_session
from backend.modules.auth.service import AuthenticatedSession
from backend.modules.habits.schemas import (
    HabitCreateRequest,
    HabitLogUpsertRequest,
    HabitUpdateRequest,
)
from backend.modules.habits.service import HabitService

habits_router = APIRouter(prefix="/api/habits", tags=["Habits"])
habit_logs_router = APIRouter(prefix="/api/habit-logs", tags=["Habit Logs"])


def _get_service(request: Request) -> HabitService:
    return HabitService(request.app.state.db)


@habits_router.get("")
def list_habits(
    request: Request,
    active_only: bool = Query(default=False),
    category_id: str | None = Query(default=None),
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).list_habits(active_only=active_only, category_id=category_id)


@habits_router.post("", status_code=201)
def create_habit(
    payload: HabitCreateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).create_habit(payload)


@habits_router.get("/{habit_id}")
def get_habit(
    habit_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).get_habit(habit_id)


@habits_router.patch("/{habit_id}")
@habits_router.put("/{habit_id}")
def update_habit(
    habit_id: str,
    payload: HabitUpdateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).update_habit(habit_id, payload)


@habits_router.delete("/{habit_id}")
def delete_habit(
    habit_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    _get_service(request).delete_habit(habit_id)
    return {"status": "deleted", "id": habit_id}


@habits_router.get("/{habit_id}/report")
def habit_monthly_report(
    habit_id: str,
    request: Request,
    jalali_year: int | None = Query(default=None, ge=1300, le=1500),
    jalali_month: int | None = Query(default=None, ge=1, le=12),
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).get_monthly_report(
        habit_id, jalali_year=jalali_year, jalali_month=jalali_month
    )


@habit_logs_router.get("")
def list_habit_logs(
    request: Request,
    habit_id: str | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).list_logs(
        habit_id=habit_id, start_date=start_date, end_date=end_date
    )


@habit_logs_router.post("", status_code=201)
def upsert_habit_log(
    payload: HabitLogUpsertRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).upsert_log(payload)


@habit_logs_router.delete("/{log_id}")
def delete_habit_log(
    log_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    _get_service(request).delete_log(log_id)
    return {"status": "deleted", "id": log_id}
