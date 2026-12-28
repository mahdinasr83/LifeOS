"""API routers for /api/goals and /api/milestones."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from backend.modules.auth.dependencies import require_active_session
from backend.modules.auth.service import AuthenticatedSession
from backend.modules.goals.schemas import (
    GoalCreateRequest,
    GoalMilestoneCreateInput,
    GoalUpdateRequest,
    MilestoneCreateRequest,
    MilestoneUpdateRequest,
)
from backend.modules.goals.service import GoalService

goals_router = APIRouter(prefix="/api/goals", tags=["Goals"])
milestones_router = APIRouter(prefix="/api/milestones", tags=["Milestones"])


def _get_service(request: Request) -> GoalService:
    return GoalService(request.app.state.db)


@goals_router.get("")
def list_goals(
    request: Request,
    horizon: str | None = Query(default=None),
    status: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    parent_goal_id: str | None = Query(default=None),
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).list_goals(
        horizon=horizon,
        status=status,
        category_id=category_id,
        parent_goal_id=parent_goal_id,
    )


@goals_router.post("", status_code=201)
def create_goal(
    payload: GoalCreateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).create_goal(payload)


@goals_router.get("/{goal_id}")
def get_goal(
    goal_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).get_goal(goal_id)


@goals_router.patch("/{goal_id}")
@goals_router.put("/{goal_id}")
def update_goal(
    goal_id: str,
    payload: GoalUpdateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).update_goal(goal_id, payload)


@goals_router.delete("/{goal_id}")
def delete_goal(
    goal_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    _get_service(request).delete_goal(goal_id)
    return {"status": "deleted", "id": goal_id}


@goals_router.post("/{goal_id}/recalculate")
def recalculate_goal(
    goal_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).recalculate_goal(goal_id)


@goals_router.post("/{goal_id}/milestones", status_code=201)
def add_goal_milestone(
    goal_id: str,
    payload: GoalMilestoneCreateInput,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).create_milestone(
        MilestoneCreateRequest(
            goal_id=goal_id,
            title=payload.title,
            description=payload.description,
            due_date_utc=payload.due_date_utc,
            weight=payload.weight,
            sort_order=payload.sort_order,
        )
    )


@milestones_router.get("")
def list_milestones(
    request: Request,
    goal_id: str | None = Query(default=None),
    project_id: str | None = Query(default=None),
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).list_milestones(goal_id=goal_id, project_id=project_id)


@milestones_router.post("", status_code=201)
def create_milestone(
    payload: MilestoneCreateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).create_milestone(payload)


@milestones_router.patch("/{milestone_id}")
@milestones_router.put("/{milestone_id}")
def update_milestone(
    milestone_id: str,
    payload: MilestoneUpdateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).update_milestone(milestone_id, payload)


@milestones_router.delete("/{milestone_id}")
def delete_milestone(
    milestone_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    _get_service(request).delete_milestone(milestone_id)
    return {"status": "deleted", "id": milestone_id}
