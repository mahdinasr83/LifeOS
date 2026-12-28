"""Timezone utilities ensuring UTC storage and Asia/Tehran display conversion."""

from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from backend.core.exceptions import ValidationError

DEFAULT_TIMEZONE = "Asia/Tehran"
UTC_TZ = timezone.utc

# Ordered to match Python's datetime.date.weekday() (0=Monday .. 6=Sunday)
PYTHON_WEEKDAY_TO_LIFEOS: tuple[str, ...] = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)

# LifeOS standard week order starts on Saturday (PRD Section 7)
LIFEOS_WEEK_ORDER: tuple[str, ...] = (
    "saturday",
    "sunday",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
)

WEEKDAY_NAMES_FA: dict[str, str] = {
    "saturday": "شنبه",
    "sunday": "یکشنبه",
    "monday": "دوشنبه",
    "tuesday": "سه‌شنبه",
    "wednesday": "چهارشنبه",
    "thursday": "پنجشنبه",
    "friday": "جمعه",
}

WEEKDAY_NAMES_EN: dict[str, str] = {
    "saturday": "Saturday",
    "sunday": "Sunday",
    "monday": "Monday",
    "tuesday": "Tuesday",
    "wednesday": "Wednesday",
    "thursday": "Thursday",
    "friday": "Friday",
}


def resolve_timezone(tz_name: str = DEFAULT_TIMEZONE) -> ZoneInfo:
    """Resolve an IANA timezone name or raise ValidationError."""
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError as exc:
        raise ValidationError(f"Unknown timezone '{tz_name}'.", code="invalid_timezone") from exc


def parse_utc_iso(value: str) -> datetime:
    """Parse an ISO-8601 timestamp string and normalize it to timezone-aware UTC."""
    if not value or not isinstance(value, str):
        raise ValidationError("Timestamp must be a non-empty ISO-8601 string.")
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValidationError(f"Invalid ISO-8601 timestamp '{value}'.") from exc
    if parsed.tzinfo is None:
        raise ValidationError(f"Timestamp '{value}' must include timezone information.")
    return parsed.astimezone(UTC_TZ)


def format_utc_iso(dt: datetime) -> str:
    """Format an aware datetime (or convert local aware datetime) to UTC ISO-8601 Z string."""
    if dt.tzinfo is None:
        raise ValidationError("Datetime must be timezone-aware before UTC formatting.")
    return dt.astimezone(UTC_TZ).strftime("%Y-%m-%dT%H:%M:%SZ")


def local_to_utc(dt: datetime, tz_name: str = DEFAULT_TIMEZONE) -> datetime:
    """Convert a naive or aware local datetime into timezone-aware UTC."""
    tz = resolve_timezone(tz_name)
    aware = dt.replace(tzinfo=tz) if dt.tzinfo is None else dt
    return aware.astimezone(UTC_TZ)


def utc_to_local(dt_or_iso: datetime | str, tz_name: str = DEFAULT_TIMEZONE) -> datetime:
    """Convert a UTC datetime or ISO string to the target local timezone."""
    dt = parse_utc_iso(dt_or_iso) if isinstance(dt_or_iso, str) else dt_or_iso
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC_TZ)
    return dt.astimezone(resolve_timezone(tz_name))


def now_in_timezone(tz_name: str = DEFAULT_TIMEZONE) -> datetime:
    """Return current aware datetime in the specified timezone."""
    return datetime.now(resolve_timezone(tz_name))


def lifeos_weekday(d: date) -> str:
    """Return canonical lowercase LifeOS weekday string ('saturday'..'friday')."""
    return PYTHON_WEEKDAY_TO_LIFEOS[d.weekday()]


def weekday_label(d: date, lang: str = "fa") -> str:
    """Return localized weekday name for a given date."""
    key = lifeos_weekday(d)
    return WEEKDAY_NAMES_FA[key] if lang == "fa" else WEEKDAY_NAMES_EN[key]
