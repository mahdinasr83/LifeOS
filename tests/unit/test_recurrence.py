"""Unit tests for task recurrence calculation rules."""

from __future__ import annotations

import pytest

from backend.core.exceptions import ValidationError
from backend.modules.tasks.recurrence import (
    compute_next_occurrence,
    has_reached_recurrence_limit,
)


def test_daily_and_interval_recurrence() -> None:
    anchor = "2026-12-28T06:00:00Z"  # 09:30 Asia/Tehran
    assert compute_next_occurrence(anchor, frequency="daily", interval_value=1) == "2026-12-29T06:00:00Z"
    assert compute_next_occurrence(anchor, frequency="interval_days", interval_value=3) == "2026-12-31T06:00:00Z"


def test_weekly_selected_weekdays_saturday_start() -> None:
    # 2026-12-28 is Monday -> selected [saturday, monday, wednesday] -> next is Wednesday 2026-12-30
    anchor_mon = "2026-12-28T08:00:00Z"
    next_wed = compute_next_occurrence(
        anchor_mon,
        frequency="weekly",
        interval_value=1,
        days_of_week=["saturday", "monday", "wednesday"],
    )
    assert next_wed == "2026-12-30T08:00:00Z"

    # From Wednesday 2026-12-30 with interval=1 -> Saturday 2027-01-02
    next_sat = compute_next_occurrence(
        next_wed,
        frequency="weekly",
        interval_value=1,
        days_of_week=["saturday", "monday", "wednesday"],
    )
    assert next_sat == "2027-01-02T08:00:00Z"


def test_monthly_clamps_end_of_month_and_yearly() -> None:
    jan_31 = "2026-01-31T09:00:00Z"
    feb_next = compute_next_occurrence(jan_31, frequency="monthly", interval_value=1, day_of_month=31)
    assert feb_next == "2026-02-28T09:00:00Z"

    yearly = compute_next_occurrence("2024-02-29T09:00:00Z", frequency="yearly", interval_value=1)
    assert yearly == "2025-02-28T09:00:00Z"


def test_custom_recurrence_and_limits() -> None:
    anchor = "2026-05-10T10:00:00Z"
    next_custom = compute_next_occurrence(
        anchor,
        frequency="custom",
        custom_pattern={"unit": "months", "interval": 2},
    )
    assert next_custom == "2026-07-10T10:00:00Z"

    with pytest.raises(ValidationError):
        compute_next_occurrence(anchor, frequency="custom", custom_pattern={"unit": "hours"})

    assert has_reached_recurrence_limit(
        occurrences_created=3,
        max_occurrences=3,
        next_occurrence_utc="2026-08-01T00:00:00Z",
        end_date_utc=None,
    ) is True

    assert has_reached_recurrence_limit(
        occurrences_created=1,
        max_occurrences=None,
        next_occurrence_utc="2026-08-02T00:00:00Z",
        end_date_utc="2026-08-01T00:00:00Z",
    ) is True
