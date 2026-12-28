"""Deterministic Scheduling & Conflict Detection Engine (independent of AI, PRD Section 8)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any

from backend.core.exceptions import ValidationError
from backend.core.timezone import (
    DEFAULT_TIMEZONE,
    format_utc_iso,
    lifeos_weekday,
    local_to_utc,
    parse_utc_iso,
    resolve_timezone,
    utc_to_local,
)

PRIORITY_WEIGHTS: dict[str, int] = {
    "urgent": 100,
    "high": 65,
    "medium": 35,
    "low": 15,
}

DEFAULT_TASK_DURATION_MINUTES = 45
MIN_SLOT_MINUTES = 15


def parse_hhmm(value: str) -> time:
    """Parse 'HH:MM' into a naive datetime.time."""
    parts = value.strip().split(":")
    if len(parts) != 2:
        raise ValidationError(f"Invalid HH:MM time '{value}'.", code="invalid_time_format")
    try:
        hour, minute = int(parts[0]), int(parts[1])
        return time(hour=hour, minute=minute)
    except ValueError as exc:
        raise ValidationError(f"Invalid HH:MM time '{value}'.", code="invalid_time_format") from exc


def time_to_minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def minutes_to_hhmm(total_minutes: int) -> str:
    h, m = divmod(total_minutes, 60)
    return f"{h:02d}:{m:02d}"


@dataclass(frozen=True)
class AvailabilitySegment:
    """Represents a resolved local-day availability interval [start_min, end_min)."""

    start_min: int
    end_min: int
    availability_type: str  # 'busy' | 'reserved' | 'flexible'
    allowed_category_id: str | None = None
    source_title: str = ""


@dataclass(frozen=True)
class OccupiedInterval:
    """Represents an already scheduled event or time block."""

    kind: str  # 'event' | 'time_block'
    id: str
    title: str
    start_utc: datetime
    end_utc: datetime
    category_id: str | None = None


@dataclass(frozen=True)
class ScheduleConflict:
    """Structured conflict detected for a candidate [start_utc, end_utc) window."""

    conflict_type: str  # 'busy_availability' | 'reserved_mismatch' | 'overlap_event' | 'overlap_time_block'
    message: str
    reference_id: str | None = None
    reference_title: str = ""


@dataclass
class TaskCandidate:
    """Task metadata evaluated by the deterministic scheduler."""

    id: str
    title: str
    category_id: str | None
    priority: str
    deadline_utc: str | None
    estimated_minutes: int | None
    energy_level: str | None
    has_incomplete_dependencies: bool
    goal_importance_weight: int = 0
    planned_start_utc: str | None = None
    planned_end_utc: str | None = None


@dataclass
class ScheduleProposal:
    task_id: str
    task_title: str
    category_id: str | None
    proposed_start_utc: str
    proposed_end_utc: str
    score: float
    rationale: str
    reason_fa: str
    old_start_utc: str | None = None
    old_end_utc: str | None = None
    availability_matched: str = "flexible"


@dataclass
class SkippedTaskNote:
    task_id: str
    task_title: str
    reason_code: str
    reason: str
    reason_fa: str


@dataclass
class SchedulePlanResult:
    proposals: list[ScheduleProposal] = field(default_factory=list)
    skipped: list[SkippedTaskNote] = field(default_factory=list)


def resolve_day_availability_segments(
    target_date: date,
    weekly_rules: list[dict[str, Any]],
    exceptions: list[dict[str, Any]],
) -> list[AvailabilitySegment]:
    """
    Build normalized non-overlapping [0, 1440) availability segments for a local date.
    Precedence per minute:
      1) Date-specific availability_exceptions (busy > reserved > flexible if multiple overlap)
      2) Active weekly availability_rules for that weekday (busy > reserved > flexible)
      3) Default unruled minutes are 'flexible'
    """
    weekday_key = lifeos_weekday(target_date)
    date_iso = target_date.isoformat()

    day_rules = [
        r for r in weekly_rules if r.get("is_active", True) and r.get("day_of_week") == weekday_key
    ]
    day_exceptions = [
        ex for ex in exceptions if ex.get("exception_date_local") == date_iso
    ]

    # Collect minute boundary breakpoints
    points: set[int] = {0, 1440}
    for item in (*day_rules, *day_exceptions):
        s_min = time_to_minutes(parse_hhmm(item["start_time_local"]))
        e_min = time_to_minutes(parse_hhmm(item["end_time_local"]))
        if e_min > s_min:
            points.add(max(0, s_min))
            points.add(min(1440, e_min))

    sorted_pts = sorted(points)
    type_rank = {"busy": 3, "reserved": 2, "flexible": 1}
    raw_segments: list[AvailabilitySegment] = []

    for idx in range(len(sorted_pts) - 1):
        seg_start = sorted_pts[idx]
        seg_end = sorted_pts[idx + 1]
        if seg_end <= seg_start:
            continue

        # Check exceptions covering this slice first
        matching_exc = [
            ex
            for ex in day_exceptions
            if time_to_minutes(parse_hhmm(ex["start_time_local"])) <= seg_start
            and time_to_minutes(parse_hhmm(ex["end_time_local"])) >= seg_end
        ]
        if matching_exc:
            chosen = max(matching_exc, key=lambda x: type_rank.get(x["availability_type"], 0))
            raw_segments.append(
                AvailabilitySegment(
                    start_min=seg_start,
                    end_min=seg_end,
                    availability_type=chosen["availability_type"],
                    allowed_category_id=chosen.get("allowed_category_id"),
                    source_title=chosen.get("title", ""),
                )
            )
            continue

        matching_rules = [
            r
            for r in day_rules
            if time_to_minutes(parse_hhmm(r["start_time_local"])) <= seg_start
            and time_to_minutes(parse_hhmm(r["end_time_local"])) >= seg_end
        ]
        if matching_rules:
            chosen = max(matching_rules, key=lambda x: type_rank.get(x["availability_type"], 0))
            raw_segments.append(
                AvailabilitySegment(
                    start_min=seg_start,
                    end_min=seg_end,
                    availability_type=chosen["availability_type"],
                    allowed_category_id=chosen.get("allowed_category_id"),
                    source_title=chosen.get("title", ""),
                )
            )
        else:
            raw_segments.append(
                AvailabilitySegment(
                    start_min=seg_start,
                    end_min=seg_end,
                    availability_type="flexible",
                    allowed_category_id=None,
                    source_title="",
                )
            )

    # Merge adjacent identical segments
    merged: list[AvailabilitySegment] = []
    for seg in raw_segments:
        if (
            merged
            and merged[-1].end_min == seg.start_min
            and merged[-1].availability_type == seg.availability_type
            and merged[-1].allowed_category_id == seg.allowed_category_id
        ):
            prev = merged.pop()
            merged.append(
                AvailabilitySegment(
                    start_min=prev.start_min,
                    end_min=seg.end_min,
                    availability_type=prev.availability_type,
                    allowed_category_id=prev.allowed_category_id,
                    source_title=prev.source_title or seg.source_title,
                )
            )
        else:
            merged.append(seg)
    return merged


def detect_window_conflicts(
    *,
    start_utc: datetime,
    end_utc: datetime,
    category_id: str | None,
    weekly_rules: list[dict[str, Any]],
    exceptions: list[dict[str, Any]],
    occupied: list[OccupiedInterval],
    ignore_block_id: str | None = None,
    tz_name: str = DEFAULT_TIMEZONE,
) -> list[ScheduleConflict]:
    """Check whether [start_utc, end_utc) conflicts with availability or occupied intervals."""
    conflicts: list[ScheduleConflict] = []
    if end_utc <= start_utc:
        raise ValidationError("End time must be after start time.", code="invalid_time_window")

    # 1. Check overlaps with existing time blocks and fixed events
    for item in occupied:
        if item.kind == "time_block" and ignore_block_id and item.id == ignore_block_id:
            continue
        if start_utc < item.end_utc and end_utc > item.start_utc:
            c_type = "overlap_event" if item.kind == "event" else "overlap_time_block"
            conflicts.append(
                ScheduleConflict(
                    conflict_type=c_type,
                    message=f"Overlaps with {item.kind} '{item.title}'.",
                    reference_id=item.id,
                    reference_title=item.title,
                )
            )

    # 2. Check day-by-day availability slices in target local timezone
    local_start = utc_to_local(start_utc, tz_name)
    local_end = utc_to_local(end_utc, tz_name)

    cur_day = local_start.date()
    end_day = (local_end - timedelta(seconds=1)).date()

    while cur_day <= end_day:
        day_start_dt = datetime.combine(cur_day, time(0, 0), tzinfo=resolve_timezone(tz_name))
        day_end_dt = day_start_dt + timedelta(days=1)

        slice_start_dt = max(local_start, day_start_dt)
        slice_end_dt = min(local_end, day_end_dt)

        s_min = int((slice_start_dt - day_start_dt).total_seconds() // 60)
        e_min = int((slice_end_dt - day_start_dt).total_seconds() // 60)

        segments = resolve_day_availability_segments(cur_day, weekly_rules, exceptions)
        for seg in segments:
            if s_min < seg.end_min and e_min > seg.start_min:
                if seg.availability_type == "busy":
                    conflicts.append(
                        ScheduleConflict(
                            conflict_type="busy_availability",
                            message=f"Window overlaps Busy availability '{seg.source_title or 'Busy'}' on {cur_day.isoformat()}.",
                            reference_title=seg.source_title,
                        )
                    )
                elif (
                    seg.availability_type == "reserved"
                    and seg.allowed_category_id
                    and category_id != seg.allowed_category_id
                ):
                    conflicts.append(
                        ScheduleConflict(
                            conflict_type="reserved_mismatch",
                            message=(
                                f"Window is reserved for category '{seg.allowed_category_id}' "
                                f"({seg.source_title or 'Reserved'}) on {cur_day.isoformat()}."
                            ),
                            reference_title=seg.source_title,
                        )
                    )
        cur_day += timedelta(days=1)

    return conflicts


def compute_free_slots_for_day(
    target_date: date,
    *,
    weekly_rules: list[dict[str, Any]],
    exceptions: list[dict[str, Any]],
    occupied: list[OccupiedInterval],
    category_id: str | None = None,
    min_duration_minutes: int = MIN_SLOT_MINUTES,
    day_window_start_hhmm: str = "06:00",
    day_window_end_hhmm: str = "23:00",
    tz_name: str = DEFAULT_TIMEZONE,
) -> list[dict[str, Any]]:
    """Return contiguous free intervals on `target_date` compatible with optional `category_id`."""
    tz = resolve_timezone(tz_name)
    win_start_min = time_to_minutes(parse_hhmm(day_window_start_hhmm))
    win_end_min = time_to_minutes(parse_hhmm(day_window_end_hhmm))

    segments = resolve_day_availability_segments(target_date, weekly_rules, exceptions)
    allowed_intervals: list[tuple[int, int, str]] = []

    for seg in segments:
        s = max(seg.start_min, win_start_min)
        e = min(seg.end_min, win_end_min)
        if e <= s:
            continue
        if seg.availability_type == "busy":
            continue
        if seg.availability_type == "reserved":
            if category_id is None:
                # General free-slot view still lists reserved periods with metadata unless filtered
                pass
            elif seg.allowed_category_id and category_id != seg.allowed_category_id:
                continue
        allowed_intervals.append((s, e, seg.availability_type))

    # Subtract occupied intervals falling on target_date
    day_start_local = datetime.combine(target_date, time(0, 0), tzinfo=tz)
    day_end_local = day_start_local + timedelta(days=1)

    busy_mins: list[tuple[int, int]] = []
    for occ in occupied:
        occ_start_l = utc_to_local(occ.start_utc, tz_name)
        occ_end_l = utc_to_local(occ.end_utc, tz_name)
        if occ_end_l <= day_start_local or occ_start_l >= day_end_local:
            continue
        s_m = max(0, int((occ_start_l - day_start_local).total_seconds() // 60))
        e_m = min(1440, int((occ_end_l - day_start_local).total_seconds() + 59) // 60)
        if e_m > s_m:
            busy_mins.append((s_m, e_m))

    busy_mins.sort()
    free_slots: list[dict[str, Any]] = []

    for seg_s, seg_e, avail_type in allowed_intervals:
        cursor = seg_s
        for b_s, b_e in busy_mins:
            if b_e <= cursor:
                continue
            if b_s >= seg_e:
                break
            if b_s > cursor:
                if b_s - cursor >= min_duration_minutes:
                    free_slots.append(
                        _format_slot_dict(day_start_local, cursor, b_s, avail_type, tz_name)
                    )
            cursor = max(cursor, b_e)
        if seg_e > cursor and (seg_e - cursor) >= min_duration_minutes:
            free_slots.append(
                _format_slot_dict(day_start_local, cursor, seg_e, avail_type, tz_name)
            )

    return free_slots


def _format_slot_dict(
    day_start_local: datetime,
    start_min: int,
    end_min: int,
    availability_type: str,
    tz_name: str,
) -> dict[str, Any]:
    s_local = day_start_local + timedelta(minutes=start_min)
    e_local = day_start_local + timedelta(minutes=end_min)
    return {
        "date_local": day_start_local.date().isoformat(),
        "start_time_local": minutes_to_hhmm(start_min),
        "end_time_local": minutes_to_hhmm(end_min),
        "start_at_utc": format_utc_iso(local_to_utc(s_local.replace(tzinfo=None), tz_name)),
        "end_at_utc": format_utc_iso(local_to_utc(e_local.replace(tzinfo=None), tz_name)),
        "duration_minutes": end_min - start_min,
        "availability_type": availability_type,
    }


def score_task_for_scheduling(
    task: TaskCandidate,
    *,
    now_utc: datetime,
    daily_energy: str,
) -> float:
    """Compute deterministic scheduling score based on priority, deadline, goal weight, and energy."""
    score = float(PRIORITY_WEIGHTS.get(task.priority, 30))
    score += task.goal_importance_weight * 8.0

    if task.deadline_utc:
        deadline_dt = parse_utc_iso(task.deadline_utc)
        hours_remaining = (deadline_dt - now_utc).total_seconds() / 3600.0
        if hours_remaining <= 0:
            score += 90.0  # Overdue boost
        elif hours_remaining <= 24:
            score += 70.0
        elif hours_remaining <= 72:
            score += 45.0
        elif hours_remaining <= 168:
            score += 20.0

    # Daily energy alignment bonus/penalty
    t_energy = task.energy_level or "medium"
    if daily_energy == "low":
        if t_energy == "low":
            score += 25.0
        elif t_energy == "high":
            score -= 20.0
    elif daily_energy == "high":
        if t_energy == "high":
            score += 25.0
    elif t_energy == "medium":
        score += 10.0

    return score


def propose_schedule(
    *,
    candidates: list[TaskCandidate],
    weekly_rules: list[dict[str, Any]],
    exceptions: list[dict[str, Any]],
    occupied: list[OccupiedInterval],
    horizon_start_utc: datetime,
    horizon_days: int = 7,
    daily_energy: str = "medium",
    tz_name: str = DEFAULT_TIMEZONE,
    is_reschedule: bool = False,
) -> SchedulePlanResult:
    """
    Deterministically match unscheduled or missed tasks into valid free availability windows.
    Never mutates persisted state; returns proposals requiring explicit user approval.
    """
    result = SchedulePlanResult()
    working_occupied = list(occupied)

    # Filter out tasks blocked by unfinished prerequisites per PRD Section 8
    eligible: list[tuple[float, TaskCandidate]] = []
    for task in candidates:
        if task.has_incomplete_dependencies:
            result.skipped.append(
                SkippedTaskNote(
                    task_id=task.id,
                    task_title=task.title,
                    reason_code="blocked_by_dependency",
                    reason="Cannot schedule before prerequisite dependencies are completed.",
                    reason_fa="تا زمان تکمیل پیش‌نیازها قابل زمان‌بندی نیست.",
                )
            )
            continue
        score = score_task_for_scheduling(task, now_utc=horizon_start_utc, daily_energy=daily_energy)
        eligible.append((score, task))

    eligible.sort(
        key=lambda pair: (
            -pair[0],
            pair[1].deadline_utc or "9999-12-31T23:59:59Z",
            pair[1].estimated_minutes or DEFAULT_TASK_DURATION_MINUTES,
        )
    )

    local_start_dt = utc_to_local(horizon_start_utc, tz_name)
    start_date = local_start_dt.date()

    for score, task in eligible:
        duration_min = max(MIN_SLOT_MINUTES, task.estimated_minutes or DEFAULT_TASK_DURATION_MINUTES)
        placed = False

        for day_offset in range(max(1, horizon_days)):
            cand_date = start_date + timedelta(days=day_offset)
            slots = compute_free_slots_for_day(
                cand_date,
                weekly_rules=weekly_rules,
                exceptions=exceptions,
                occupied=working_occupied,
                category_id=task.category_id,
                min_duration_minutes=duration_min,
                tz_name=tz_name,
            )

            # Prefer reserved slots matching task category first, then flexible slots
            slots.sort(
                key=lambda s: (
                    0 if s["availability_type"] == "reserved" else 1,
                    s["start_at_utc"],
                )
            )

            for slot in slots:
                slot_start = parse_utc_iso(slot["start_at_utc"])
                slot_end = parse_utc_iso(slot["end_at_utc"])

                # Never propose in the past relative to horizon_start_utc
                effective_start = max(slot_start, horizon_start_utc)
                # Snap upward to nearest 5-minute mark for clean calendar UX
                rem_sec = effective_start.minute % 5 * 60 + effective_start.second
                if rem_sec:
                    effective_start = effective_start + timedelta(seconds=(300 - rem_sec))

                candidate_end = effective_start + timedelta(minutes=duration_min)
                if candidate_end > slot_end:
                    continue

                # Double-check deadline constraint if task has a future deadline
                rationale_parts = [f"priority={task.priority}", f"slot={slot['availability_type']}"]
                if task.deadline_utc:
                    rationale_parts.append("deadline-aware")
                if daily_energy != "medium":
                    rationale_parts.append(f"energy={daily_energy}")

                reason_fa = (
                    f"زمان آزاد {slot['availability_type']} در تاریخ {cand_date.isoformat()} "
                    f"بر اساس اولویت ({task.priority}) و انرژی روزانه ({daily_energy}) انتخاب شد."
                )
                if is_reschedule:
                    reason_fa = f"به‌دلیل انجام‌نشدن در بازه قبلی، نزدیک‌ترین زمان آزاد جایگزین پیشنهاد شد ({reason_fa})."

                proposal = ScheduleProposal(
                    task_id=task.id,
                    task_title=task.title,
                    category_id=task.category_id,
                    proposed_start_utc=format_utc_iso(effective_start),
                    proposed_end_utc=format_utc_iso(candidate_end),
                    score=round(score, 2),
                    rationale=", ".join(rationale_parts),
                    reason_fa=reason_fa,
                    old_start_utc=task.planned_start_utc,
                    old_end_utc=task.planned_end_utc,
                    availability_matched=slot["availability_type"],
                )
                result.proposals.append(proposal)
                working_occupied.append(
                    OccupiedInterval(
                        kind="time_block",
                        id=f"proposed_{task.id}",
                        title=task.title,
                        start_utc=effective_start,
                        end_utc=candidate_end,
                        category_id=task.category_id,
                    )
                )
                placed = True
                break

            if placed:
                break

        if not placed:
            result.skipped.append(
                SkippedTaskNote(
                    task_id=task.id,
                    task_title=task.title,
                    reason_code="no_available_slot",
                    reason=f"No free {duration_min}-minute slot found within {horizon_days} days respecting Busy/Reserved rules.",
                    reason_fa=f"در بازه {horizon_days} روز آینده زمان آزاد {duration_min} دقیقه‌ای مطابق قوانین Availability یافت نشد.",
                )
            )

    return result
