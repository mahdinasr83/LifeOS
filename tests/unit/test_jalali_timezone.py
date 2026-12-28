"""Unit tests for pure-Python Jalali calendar and Asia/Tehran timezone utilities."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from backend.core.exceptions import ValidationError
from backend.core.jalali import (
    JalaliDate,
    dual_date_info,
    format_jalali,
    gregorian_to_jalali,
    is_jalali_leap,
    jalali_month_days,
    jalali_to_gregorian,
    parse_jalali_str,
    saturday_week_bounds,
)
from backend.core.timezone import (
    DEFAULT_TIMEZONE,
    format_utc_iso,
    lifeos_weekday,
    local_to_utc,
    parse_utc_iso,
    utc_to_local,
)


@pytest.mark.parametrize(
    ("g_tuple", "j_tuple"),
    [
        ((2024, 3, 19), (1402, 12, 29)),
        ((2024, 3, 20), (1403, 1, 1)),
        ((2025, 3, 20), (1403, 12, 30)),
        ((2025, 3, 21), (1404, 1, 1)),
        ((2026, 3, 20), (1404, 12, 29)),
        ((2026, 3, 21), (1405, 1, 1)),
        ((2026, 12, 28), (1405, 10, 7)),
        ((2020, 3, 20), (1399, 1, 1)),
        ((2021, 3, 20), (1399, 12, 30)),
        ((2021, 3, 21), (1400, 1, 1)),
    ],
)
def test_known_jalali_gregorian_reference_dates(
    g_tuple: tuple[int, int, int],
    j_tuple: tuple[int, int, int],
) -> None:
    j_date = gregorian_to_jalali(*g_tuple)
    assert (j_date.year, j_date.month, j_date.day) == j_tuple
    assert jalali_to_gregorian(*j_tuple) == date(*g_tuple)


def test_jalali_roundtrip_forty_years() -> None:
    """Verify lossless bidirectional conversion across 40+ years (14,600+ consecutive days)."""
    current = date(2000, 1, 1)
    end = date(2040, 12, 31)
    while current <= end:
        j = gregorian_to_jalali(current.year, current.month, current.day)
        g_back = jalali_to_gregorian(j.year, j.month, j.day)
        assert g_back == current
        current += timedelta(days=1)


def test_jalali_leap_and_month_lengths() -> None:
    assert is_jalali_leap(1403) is True
    assert is_jalali_leap(1404) is False
    assert jalali_month_days(1403, 12) == 30
    assert jalali_month_days(1404, 12) == 29
    assert jalali_month_days(1405, 1) == 31
    assert jalali_month_days(1405, 7) == 30


@pytest.mark.parametrize("bad_date", ["1404/12/30", "1405/07/31", "1405/13/01", "1405/00/10", "invalid"])
def test_invalid_jalali_dates_raise_validation_error(bad_date: str) -> None:
    with pytest.raises(ValidationError):
        parse_jalali_str(bad_date)


def test_saturday_week_start_and_dual_info() -> None:
    # 2026-12-28 is Monday; its Saturday-start week runs 2026-12-26 (Sat) .. 2027-01-01 (Fri)
    monday = date(2026, 12, 28)
    assert lifeos_weekday(monday) == "monday"
    week_start, week_end = saturday_week_bounds(monday)
    assert week_start == date(2026, 12, 26)
    assert week_end == date(2027, 1, 1)
    assert lifeos_weekday(week_start) == "saturday"
    assert lifeos_weekday(week_end) == "friday"

    info = dual_date_info(monday, DEFAULT_TIMEZONE)
    assert info["jalali"]["slash"] == "1405/10/07"
    assert info["weekday"]["fa"] == "دوشنبه"
    assert info["week"]["starts_on"] == "saturday"
    assert format_jalali(JalaliDate(1405, 10, 7), lang="fa", include_weekday=True) == "دوشنبه، 7 دی 1405"


def test_tehran_timezone_utc_roundtrip() -> None:
    # 19:17:34 Asia/Tehran (+03:30) == 15:47:34 UTC
    tehran_naive = datetime(2026, 12, 28, 19, 17, 34)
    utc_dt = local_to_utc(tehran_naive, "Asia/Tehran")
    assert utc_dt == datetime(2026, 12, 28, 15, 47, 34, tzinfo=timezone.utc)

    iso_utc = format_utc_iso(utc_dt)
    assert iso_utc == "2026-12-28T15:47:34Z"

    parsed_utc = parse_utc_iso(iso_utc)
    assert parsed_utc == utc_dt

    tehran_back = utc_to_local(iso_utc, "Asia/Tehran")
    assert tehran_back.hour == 19
    assert tehran_back.minute == 17
    assert tehran_back.utcoffset() == timedelta(hours=3, minutes=30)
