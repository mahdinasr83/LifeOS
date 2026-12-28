"""Unit tests for deterministic scheduling engine, availability layering, and conflict detection."""

from __future__ import annotations

from datetime import date, datetime, timezone

from backend.core.scheduler_engine import (
    OccupiedInterval,
    TaskCandidate,
    compute_free_slots_for_day,
    detect_window_conflicts,
    propose_schedule,
    resolve_day_availability_segments,
)


def test_availability_layering_and_exception_override() -> None:
    # 2026-12-28 is Monday
    monday = date(2026, 12, 28)
    rules = [
        {
            "title": "Work",
            "day_of_week": "monday",
            "start_time_local": "08:15",
            "end_time_local": "17:15",
            "availability_type": "reserved",
            "allowed_category_id": "cat_work",
            "is_active": True,
        },
        {
            "title": "Sleep",
            "day_of_week": "monday",
            "start_time_local": "00:00",
            "end_time_local": "07:00",
            "availability_type": "busy",
            "allowed_category_id": None,
            "is_active": True,
        },
    ]
    exceptions = [
        {
            "title": "Leave day",
            "exception_date_local": "2026-12-28",
            "start_time_local": "08:15",
            "end_time_local": "17:15",
            "availability_type": "flexible",
            "allowed_category_id": None,
        }
    ]

    segs_no_exc = resolve_day_availability_segments(monday, rules, [])
    assert any(s.availability_type == "busy" and s.start_min == 0 and s.end_min == 420 for s in segs_no_exc)
    assert any(
        s.availability_type == "reserved" and s.allowed_category_id == "cat_work"
        for s in segs_no_exc
    )

    segs_with_exc = resolve_day_availability_segments(monday, rules, exceptions)
    assert not any(s.availability_type == "reserved" for s in segs_with_exc)
    assert any(s.availability_type == "busy" and s.end_min == 420 for s in segs_with_exc)


def test_conflict_detection_busy_reserved_and_overlaps() -> None:
    rules = [
        {
            "title": "Work",
            "day_of_week": "monday",
            "start_time_local": "08:15",
            "end_time_local": "17:15",
            "availability_type": "reserved",
            "allowed_category_id": "cat_work",
            "is_active": True,
        },
        {
            "title": "Sleep",
            "day_of_week": "monday",
            "start_time_local": "00:00",
            "end_time_local": "07:00",
            "availability_type": "busy",
            "allowed_category_id": None,
            "is_active": True,
        },
    ]
    # 09:00-10:00 Asia/Tehran == 05:30-06:30 UTC on Monday 2026-12-28
    work_start = datetime(2026, 12, 28, 5, 30, tzinfo=timezone.utc)
    work_end = datetime(2026, 12, 28, 6, 30, tzinfo=timezone.utc)

    # Personal task inside cat_work reserved window -> reserved_mismatch
    c_reserved = detect_window_conflicts(
        start_utc=work_start,
        end_utc=work_end,
        category_id="cat_personal",
        weekly_rules=rules,
        exceptions=[],
        occupied=[],
    )
    assert [c.conflict_type for c in c_reserved] == ["reserved_mismatch"]

    # Work task inside same window -> zero conflicts
    assert (
        detect_window_conflicts(
            start_utc=work_start,
            end_utc=work_end,
            category_id="cat_work",
            weekly_rules=rules,
            exceptions=[],
            occupied=[],
        )
        == []
    )

    # Busy window (02:30-03:30 Tehran == 2026-12-27T23:00Z .. 2026-12-28T00:00Z)
    c_busy = detect_window_conflicts(
        start_utc=datetime(2026, 12, 27, 23, 0, tzinfo=timezone.utc),
        end_utc=datetime(2026, 12, 28, 0, 0, tzinfo=timezone.utc),
        category_id="cat_work",
        weekly_rules=rules,
        exceptions=[],
        occupied=[],
    )
    assert [c.conflict_type for c in c_busy] == ["busy_availability"]

    # Occupied block overlap & ignore_block_id
    occupied = [
        OccupiedInterval(
            kind="time_block",
            id="blk_1",
            title="Existing",
            start_utc=work_start,
            end_utc=work_end,
        )
    ]
    c_ov = detect_window_conflicts(
        start_utc=work_start,
        end_utc=work_end,
        category_id="cat_work",
        weekly_rules=rules,
        exceptions=[],
        occupied=occupied,
    )
    assert [c.conflict_type for c in c_ov] == ["overlap_time_block"]
    assert (
        detect_window_conflicts(
            start_utc=work_start,
            end_utc=work_end,
            category_id="cat_work",
            weekly_rules=rules,
            exceptions=[],
            occupied=occupied,
            ignore_block_id="blk_1",
        )
        == []
    )


def test_deterministic_propose_schedule_respects_dependencies_and_reserved() -> None:
    rules = [
        {
            "title": "Work",
            "day_of_week": "monday",
            "start_time_local": "08:15",
            "end_time_local": "17:15",
            "availability_type": "reserved",
            "allowed_category_id": "cat_work",
            "is_active": True,
        }
    ]
    candidates = [
        TaskCandidate(
            id="t_work",
            title="Sprint Planning",
            category_id="cat_work",
            priority="high",
            deadline_utc=None,
            estimated_minutes=60,
            energy_level="medium",
            has_incomplete_dependencies=False,
        ),
        TaskCandidate(
            id="t_study",
            title="Read Paper",
            category_id="cat_study",
            priority="medium",
            deadline_utc=None,
            estimated_minutes=45,
            energy_level="low",
            has_incomplete_dependencies=False,
        ),
        TaskCandidate(
            id="t_blocked",
            title="Blocked Task",
            category_id="cat_work",
            priority="urgent",
            deadline_utc=None,
            estimated_minutes=30,
            energy_level="high",
            has_incomplete_dependencies=True,
        ),
    ]

    # Monday morning 08:00 Tehran == 04:30 UTC
    horizon_start = datetime(2026, 12, 28, 4, 30, tzinfo=timezone.utc)
    plan = propose_schedule(
        candidates=candidates,
        weekly_rules=rules,
        exceptions=[],
        occupied=[],
        horizon_start_utc=horizon_start,
        horizon_days=2,
        daily_energy="medium",
    )

    assert [s.task_id for s in plan.skipped] == ["t_blocked"]
    assert plan.skipped[0].reason_code == "blocked_by_dependency"

    by_id = {p.task_id: p for p in plan.proposals}
    assert by_id["t_work"].availability_matched == "reserved"
    # Study task cannot be placed inside 08:15-17:15 cat_work reserved window; must be flexible (>= 17:15 Tehran or early 08:00-08:15 won't fit 45m)
    assert by_id["t_study"].availability_matched == "flexible"
    assert by_id["t_study"].proposed_start_utc >= "2026-12-28T13:45:00Z"  # 17:15 Tehran == 13:45 UTC
