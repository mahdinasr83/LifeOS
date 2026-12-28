"""Recurrence scheduling calculations supporting daily, weekly, monthly, yearly, interval, and custom rules."""

from __future__ import annotations

import calendar
import json
from datetime import datetime, timedelta
from typing import Any

from backend.core.exceptions import ValidationError
from backend.core.timezone import (
    DEFAULT_TIMEZONE,
    format_utc_iso,
    lifeos_weekday,
    local_to_utc,
    parse_utc_iso,
    utc_to_local,
)


def _add_months(dt: datetime, months: int, target_day: int | None = None) -> datetime:
    """Shift a datetime forward by `months` calendar months, clamping day to month length."""
    total_months = (dt.year * 12 + (dt.month - 1)) + months
    new_year = total_months // 12
    new_month = (total_months % 12) + 1
    max_day = calendar.monthrange(new_year, new_month)[1]
    desired_day = target_day if target_day is not None else dt.day
    new_day = min(desired_day, max_day)
    return dt.replace(year=new_year, month=new_month, day=new_day)


def compute_next_occurrence(
    anchor_utc_iso: str,
    *,
    frequency: str,
    interval_value: int = 1,
    days_of_week: list[str] | None = None,
    day_of_month: int | None = None,
    month_of_year: int | None = None,
    custom_pattern: dict[str, Any] | None = None,
    tz_name: str = DEFAULT_TIMEZONE,
) -> str:
    """Compute the next occurrence UTC ISO timestamp after `anchor_utc_iso` in local calendar terms."""
    anchor_utc = parse_utc_iso(anchor_utc_iso)
    local_dt = utc_to_local(anchor_utc, tz_name)
    interval = max(1, int(interval_value))

    if frequency in ("daily", "interval_days"):
        next_local = local_dt + timedelta(days=interval)
    elif frequency == "weekly":
        selected = {d.lower() for d in (days_of_week or [])}
        if not selected:
            next_local = local_dt + timedelta(weeks=interval)
        else:
            # Scan forward up to interval * 7 + 7 days to locate next matching weekday
            next_local = None
            base_week_anchor = local_dt - timedelta(days=(local_dt.weekday() - 5) % 7)
            for offset in range(1, (interval * 7) + 14):
                candidate = local_dt + timedelta(days=offset)
                cand_week_anchor = candidate - timedelta(days=(candidate.weekday() - 5) % 7)
                weeks_elapsed = (cand_week_anchor.date() - base_week_anchor.date()).days // 7
                if weeks_elapsed == 0 or (weeks_elapsed % interval == 0):
                    if lifeos_weekday(candidate.date()) in selected:
                        next_local = candidate
                        break
            if next_local is None:
                next_local = local_dt + timedelta(weeks=interval)
    elif frequency == "monthly":
        next_local = _add_months(local_dt, interval, target_day=day_of_month)
    elif frequency == "yearly":
        target_year = local_dt.year + interval
        target_month = month_of_year or local_dt.month
        target_day = day_of_month or local_dt.day
        max_day = calendar.monthrange(target_year, target_month)[1]
        next_local = local_dt.replace(
            year=target_year,
            month=target_month,
            day=min(target_day, max_day),
        )
    elif frequency == "custom":
        pattern = custom_pattern or {}
        unit = pattern.get("unit", "days")
        step = max(1, int(pattern.get("interval", interval)))
        if unit == "days":
            next_local = local_dt + timedelta(days=step)
        elif unit == "weeks":
            return compute_next_occurrence(
                anchor_utc_iso,
                frequency="weekly",
                interval_value=step,
                days_of_week=pattern.get("days_of_week") or days_of_week,
                tz_name=tz_name,
            )
        elif unit == "months":
            next_local = _add_months(local_dt, step, target_day=pattern.get("day_of_month") or day_of_month)
        else:
            raise ValidationError(f"Unsupported custom recurrence unit '{unit}'.", code="invalid_recurrence")
    else:
        raise ValidationError(f"Unsupported recurrence frequency '{frequency}'.", code="invalid_recurrence")

    return format_utc_iso(local_to_utc(next_local.replace(tzinfo=None), tz_name))


def has_reached_recurrence_limit(
    *,
    occurrences_created: int,
    max_occurrences: int | None,
    next_occurrence_utc: str | None,
    end_date_utc: str | None,
) -> bool:
    """Return True if a recurrence rule has reached its count or end-date bound."""
    if max_occurrences is not None and occurrences_created >= max_occurrences:
        return True
    if end_date_utc and next_occurrence_utc:
        if parse_utc_iso(next_occurrence_utc) > parse_utc_iso(end_date_utc):
            return True
    return False


def parse_rule_json_fields(row) -> dict[str, Any]:
    """Decode JSON fields stored inside recurrence_rules row."""
    try:
        days = json.loads(row["days_of_week_json"])
    except (json.JSONDecodeError, TypeError):
        days = []
    try:
        custom = json.loads(row["custom_pattern_json"])
    except (json.JSONDecodeError, TypeError):
        custom = {}
    return {
        "id": row["id"],
        "task_id": row["task_id"],
        "frequency": row["frequency"],
        "interval_value": row["interval_value"],
        "days_of_week": days,
        "day_of_month": row["day_of_month"],
        "month_of_year": row["month_of_year"],
        "custom_pattern": custom,
        "max_occurrences": row["max_occurrences"],
        "end_date_utc": row["end_date_utc"],
        "occurrences_created": row["occurrences_created"],
        "next_occurrence_utc": row["next_occurrence_utc"],
        "is_active": bool(row["is_active"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
