"""API router for /api/projects endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from backend.modules.auth.dependencies import require_active_session
from backend.modules.auth.service import AuthenticatedSession
from backend.modules.goals.schemas import MilestoneCreateRequest
from backend.modules.goals.service import GoalService
from backend.modules.projects.schemas import (
    ProjectCreateRequest,
    ProjectMilestoneInput,
    ProjectUpdateRequest,
)
from backend.modules.projects.service import ProjectService

router = APIRouter(prefix="/api/projects", tags=["Projects"])


def _get_service(request: Request) -> ProjectService:
    return ProjectService(request.app.state.db)


@router.get("")
def list_projects(
    request: Request,
    mode: str | None = Query(default=None),
    status: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    goal_id: str | None = Query(default=None),
    search: str | None = Query(default=None),
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).list_projects(
        mode=mode,
        status=status,
        priority=priority,
        category_id=category_id,
        goal_id=goal_id,
        search=search,
    )


@router.post("", status_code=201)
def create_project(
    payload: ProjectCreateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).create_project(payload)


@router.get("/{project_id}")
def get_project(
    project_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).get_project(project_id)


@router.patch("/{project_id}")
@router.put("/{project_id}")
def update_project(
    project_id: str,
    payload: ProjectUpdateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).update_project(project_id, payload)


@router.delete("/{project_id}")
def delete_project(
    project_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    _get_service(request).delete_project(project_id)
    return {"status": "deleted", "id": project_id}


@router.get("/{project_id}/milestones")
def list_project_milestones(
    project_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    _get_service(request).get_project(project_id)
    return GoalService(request.app.state.db).list_milestones(project_id=project_id)


@router.post("/{project_id}/milestones", status_code=201)
def add_project_milestone(
    project_id: str,
    payload: ProjectMilestoneInput,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return GoalService(request.app.state.db).create_milestone(
        MilestoneCreateRequest(
            project_id=project_id,
            title=payload.title,
            description=payload.description,
            due_date_utc=payload.due_date_utc,
            sort_order=payload.sort_order,
        )
    )
