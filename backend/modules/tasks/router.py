"""API router for /api/tasks and all task sub-resources."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel

from backend.modules.auth.dependencies import require_active_session
from backend.modules.auth.service import AuthenticatedSession
from backend.modules.tasks.schemas import (
    DependencyCreateRequest,
    DependencySummary,
    RecurrenceOccurrenceResponse,
    RecurrenceRuleResponse,
    RecurrenceRuleUpsertRequest,
    ReminderCreateRequest,
    ReminderResponse,
    SubtaskCreateRequest,
    SubtaskResponse,
    SubtaskUpdateRequest,
    TaskCreateRequest,
    TaskHistoryResponse,
    TaskResponse,
    TaskUpdateRequest,
    TimeLogCreateRequest,
    TimeLogResponse,
)
from backend.modules.tasks.service import TaskService

router = APIRouter(prefix="/api/tasks", tags=["Tasks"])


class TimerStopRequest(BaseModel):
    note: str = ""


def _get_service(request: Request) -> TaskService:
    return TaskService(request.app.state.db)


@router.get("", response_model=list[TaskResponse])
def list_tasks(
    request: Request,
    search: str | None = Query(default=None),
    status: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    tag: str | None = Query(default=None),
    goal_id: str | None = Query(default=None),
    project_id: str | None = Query(default=None),
    parent_task_id: str | None = Query(default=None),
    include_archived: bool = Query(default=False),
    unscheduled_only: bool = Query(default=False),
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).list_tasks(
        search=search,
        status=status,
        priority=priority,
        category_id=category_id,
        tag=tag,
        goal_id=goal_id,
        project_id=project_id,
        parent_task_id=parent_task_id,
        include_archived=include_archived,
        unscheduled_only=unscheduled_only,
    )


@router.post("", response_model=TaskResponse, status_code=201)
def create_task(
    payload: TaskCreateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).create_task(payload)


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(
    task_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).get_task(task_id)


@router.put("/{task_id}", response_model=TaskResponse)
@router.patch("/{task_id}", response_model=TaskResponse)
def update_task(
    task_id: str,
    payload: TaskUpdateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).update_task(task_id, payload)


@router.delete("/{task_id}")
def delete_task(
    task_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    _get_service(request).delete_task(task_id)
    return {"status": "deleted", "id": task_id}


# --- Subtasks ---
@router.get("/{task_id}/subtasks", response_model=list[SubtaskResponse])
def list_subtasks(
    task_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).list_subtasks(task_id)


@router.post("/{task_id}/subtasks", response_model=SubtaskResponse, status_code=201)
def create_subtask(
    task_id: str,
    payload: SubtaskCreateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).create_subtask(task_id, payload)


@router.patch("/{task_id}/subtasks/{subtask_id}", response_model=SubtaskResponse)
def update_subtask(
    task_id: str,
    subtask_id: str,
    payload: SubtaskUpdateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).update_subtask(task_id, subtask_id, payload)


@router.delete("/{task_id}/subtasks/{subtask_id}")
def delete_subtask(
    task_id: str,
    subtask_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    _get_service(request).delete_subtask(task_id, subtask_id)
    return {"status": "deleted", "id": subtask_id}


# --- Dependencies ---
@router.get("/{task_id}/dependencies")
def list_dependencies(
    task_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).list_dependencies(task_id)


@router.post("/{task_id}/dependencies", response_model=DependencySummary, status_code=201)
def add_dependency(
    task_id: str,
    payload: DependencyCreateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).add_dependency(task_id, payload)


@router.delete("/{task_id}/dependencies/{depends_on_task_id}")
def remove_dependency(
    task_id: str,
    depends_on_task_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    _get_service(request).remove_dependency(task_id, depends_on_task_id)
    return {"status": "deleted", "depends_on_task_id": depends_on_task_id}


# --- Reminders ---
@router.get("/{task_id}/reminders", response_model=list[ReminderResponse])
def list_reminders(
    task_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).list_reminders(task_id)


@router.post("/{task_id}/reminders", response_model=ReminderResponse, status_code=201)
def add_reminder(
    task_id: str,
    payload: ReminderCreateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).add_reminder(task_id, payload)


@router.delete("/{task_id}/reminders/{reminder_id}")
def delete_reminder(
    task_id: str,
    reminder_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    _get_service(request).delete_reminder(task_id, reminder_id)
    return {"status": "deleted", "id": reminder_id}


# --- Recurrence ---
@router.put("/{task_id}/recurrence", response_model=RecurrenceRuleResponse)
def set_recurrence(
    task_id: str,
    payload: RecurrenceRuleUpsertRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).set_recurrence(task_id, payload)


@router.delete("/{task_id}/recurrence")
def delete_recurrence(
    task_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    _get_service(request).delete_recurrence(task_id)
    return {"status": "deleted"}


@router.get("/{task_id}/recurrence/occurrences", response_model=list[RecurrenceOccurrenceResponse])
def list_recurrence_occurrences(
    task_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).list_recurrence_occurrences(task_id)


@router.post("/{task_id}/recurrence/skip", response_model=TaskResponse)
def skip_recurrence_occurrence(
    task_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).skip_recurrence_occurrence(task_id)


# --- Timer & Time Logs ---
@router.post("/{task_id}/timer/start", response_model=TimeLogResponse, status_code=201)
def start_timer(
    task_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).start_timer(task_id)


@router.post("/{task_id}/timer/stop", response_model=TimeLogResponse)
def stop_timer(
    task_id: str,
    request: Request,
    payload: TimerStopRequest | None = None,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).stop_timer(task_id, note=payload.note if payload else "")


@router.get("/{task_id}/time-logs", response_model=list[TimeLogResponse])
def list_time_logs(
    task_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).list_time_logs(task_id)


@router.post("/{task_id}/time-logs", response_model=TimeLogResponse, status_code=201)
def add_manual_time_log(
    task_id: str,
    payload: TimeLogCreateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).add_manual_time_log(task_id, payload)


# --- Change History ---
@router.get("/{task_id}/history", response_model=list[TaskHistoryResponse])
def list_task_history(
    task_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).list_history(task_id)
