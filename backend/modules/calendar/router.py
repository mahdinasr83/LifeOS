"""API routers for /api/calendar, /api/time-blocks, and /api/availability."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from backend.modules.auth.dependencies import require_active_session
from backend.modules.auth.service import AuthenticatedSession
from backend.modules.calendar.schemas import (
    AvailabilityExceptionCreateRequest,
    AvailabilityRuleCreateRequest,
    AvailabilityRuleUpdateRequest,
    CalendarViewMode,
    ConflictCheckRequest,
    EventCreateRequest,
    EventUpdateRequest,
    RescheduleMissedRequest,
    ScheduleApplyRequest,
    ScheduleSuggestRequest,
    TimeBlockCreateRequest,
    TimeBlockUpdateRequest,
)
from backend.modules.calendar.service import CalendarService

calendar_router = APIRouter(prefix="/api/calendar", tags=["Calendar"])
time_blocks_router = APIRouter(prefix="/api/time-blocks", tags=["Time Blocks"])
availability_router = APIRouter(prefix="/api/availability", tags=["Availability"])


def _get_service(request: Request) -> CalendarService:
    return CalendarService(request.app.state.db)


# --- /api/calendar ---
@calendar_router.get("/view")
def get_calendar_view(
    request: Request,
    view: CalendarViewMode = Query(default="week"),
    anchor_date: str | None = Query(default=None),
    calendar_mode: str | None = Query(default=None),
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).get_calendar_view(
        view=view,
        anchor_date_str=anchor_date,
        calendar_mode_override=calendar_mode,
    )


@calendar_router.get("/events")
def list_events(
    request: Request,
    start_utc: str | None = Query(default=None),
    end_utc: str | None = Query(default=None),
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).list_events(start_utc=start_utc, end_utc=end_utc)


@calendar_router.post("/events", status_code=201)
def create_event(
    payload: EventCreateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).create_event(payload)


@calendar_router.patch("/events/{event_id}")
@calendar_router.put("/events/{event_id}")
def update_event(
    event_id: str,
    payload: EventUpdateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).update_event(event_id, payload)


@calendar_router.delete("/events/{event_id}")
def delete_event(
    event_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    _get_service(request).delete_event(event_id)
    return {"status": "deleted", "id": event_id}


@calendar_router.post("/schedule/suggest")
def suggest_schedule(
    payload: ScheduleSuggestRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    """Propose deterministic time blocks for unscheduled tasks (does not mutate DB)."""
    return _get_service(request).suggest_schedule(payload)


@calendar_router.post("/schedule/reschedule-missed")
def suggest_reschedule_missed(
    payload: RescheduleMissedRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    """Propose replacement slots for unfinished past-planned tasks (requires user approval)."""
    return _get_service(request).suggest_reschedule_missed(payload)


@calendar_router.post("/schedule/apply")
def apply_schedule(
    payload: ScheduleApplyRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    """Apply user-approved schedule proposals atomically."""
    applied = _get_service(request).apply_schedule_proposals(payload)
    return {"applied_count": len(applied), "time_blocks": applied}


# --- /api/time-blocks ---
@time_blocks_router.get("")
def list_time_blocks(
    request: Request,
    start_utc: str | None = Query(default=None),
    end_utc: str | None = Query(default=None),
    task_id: str | None = Query(default=None),
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).list_time_blocks(
        start_utc=start_utc, end_utc=end_utc, task_id=task_id
    )


@time_blocks_router.post("/check-conflicts")
def check_conflicts(
    payload: ConflictCheckRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    conflicts = _get_service(request).check_conflicts(payload)
    return {"has_conflicts": len(conflicts) > 0, "conflicts": conflicts}


@time_blocks_router.post("", status_code=201)
def create_time_block(
    payload: TimeBlockCreateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).create_time_block(payload)


@time_blocks_router.patch("/{block_id}")
@time_blocks_router.put("/{block_id}")
def update_time_block(
    block_id: str,
    payload: TimeBlockUpdateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).update_time_block(block_id, payload)


@time_blocks_router.delete("/{block_id}")
def delete_time_block(
    block_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    _get_service(request).delete_time_block(block_id)
    return {"status": "deleted", "id": block_id}


# --- /api/availability ---
@availability_router.get("")
def get_availability(
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).get_availability()


@availability_router.post("/rules", status_code=201)
def create_availability_rule(
    payload: AvailabilityRuleCreateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).create_availability_rule(payload)


@availability_router.patch("/rules/{rule_id}")
@availability_router.put("/rules/{rule_id}")
def update_availability_rule(
    rule_id: str,
    payload: AvailabilityRuleUpdateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).update_availability_rule(rule_id, payload)


@availability_router.delete("/rules/{rule_id}")
def delete_availability_rule(
    rule_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    _get_service(request).delete_availability_rule(rule_id)
    return {"status": "deleted", "id": rule_id}


@availability_router.post("/exceptions", status_code=201)
def create_availability_exception(
    payload: AvailabilityExceptionCreateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).create_availability_exception(payload)


@availability_router.delete("/exceptions/{exception_id}")
def delete_availability_exception(
    exception_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    _get_service(request).delete_availability_exception(exception_id)
    return {"status": "deleted", "id": exception_id}
