"""Pure-Python bidirectional Jalali (Solar Hijri) and Gregorian calendar utilities."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from backend.core.exceptions import ValidationError
from backend.core.timezone import (
    DEFAULT_TIMEZONE,
    WEEKDAY_NAMES_EN,
    WEEKDAY_NAMES_FA,
    lifeos_weekday,
    utc_to_local,
)

JALALI_MONTHS_FA: tuple[str, ...] = (
    "فروردین",
    "اردیبهشت",
    "خرداد",
    "تیر",
    "مرداد",
    "شهریور",
    "مهر",
    "آبان",
    "آذر",
    "دی",
    "بهمن",
    "اسفند",
)

JALALI_MONTHS_EN: tuple[str, ...] = (
    "Farvardin",
    "Ordibehesht",
    "Khordad",
    "Tir",
    "Mordad",
    "Shahrivar",
    "Mehr",
    "Aban",
    "Azar",
    "Dey",
    "Bahman",
    "Esfand",
)

GREGORIAN_MONTHS_EN: tuple[str, ...] = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)

# 33-year cycle remainders (exact alignment with official Iranian calendar 1178-1633 SH)
_JALALI_LEAP_REMAINDERS = frozenset({1, 5, 9, 13, 17, 22, 26, 30})


@dataclass(frozen=True, order=True)
class JalaliDate:
    """Represents a validated Jalali (Solar Hijri) calendar date."""

    year: int
    month: int
    day: int

    def __post_init__(self) -> None:
        validate_jalali_date(self.year, self.month, self.day)

    def isoformat(self) -> str:
        """Return YYYY-MM-DD formatted Jalali date."""
        return f"{self.year:04d}-{self.month:02d}-{self.day:02d}"

    def slash_format(self) -> str:
        """Return YYYY/MM/DD formatted Jalali date."""
        return f"{self.year:04d}/{self.month:02d}/{self.day:02d}"

    def to_gregorian(self) -> date:
        """Convert this Jalali date to a standard Python Gregorian date."""
        return jalali_to_gregorian(self.year, self.month, self.day)


def is_jalali_leap(jy: int) -> bool:
    """Return True if the given Jalali year is a leap year (30-day Esfand)."""
    return (jy % 33) in _JALALI_LEAP_REMAINDERS


def jalali_month_days(jy: int, jm: int) -> int:
    """Return number of days in Jalali month jm (1..12) of year jy."""
    if not 1 <= jm <= 12:
        raise ValidationError(f"Jalali month must be between 1 and 12, got {jm}.")
    if jm <= 6:
        return 31
    if jm <= 11:
        return 30
    return 30 if is_jalali_leap(jy) else 29


def validate_jalali_date(jy: int, jm: int, jd: int) -> None:
    """Validate Jalali year, month, and day bounds."""
    if jy < 1 or jy > 3000:
        raise ValidationError(f"Jalali year {jy} is out of supported range (1..3000).")
    max_day = jalali_month_days(jy, jm)
    if not 1 <= jd <= max_day:
        raise ValidationError(
            f"Jalali day {jd} is invalid for {jy:04d}/{jm:02d} (max {max_day})."
        )


def gregorian_to_jalali(gy: int, gm: int, gd: int) -> JalaliDate:
    """Convert Gregorian (gy, gm, gd) to JalaliDate using exact integer arithmetic."""
    try:
        date(gy, gm, gd)
    except ValueError as exc:
        raise ValidationError(f"Invalid Gregorian date {gy:04d}-{gm:02d}-{gd:02d}.") from exc

    g_d_m = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
    gy2 = gy + 1 if gm > 2 else gy
    days = (
        355666
        + (365 * gy)
        + ((gy2 + 3) // 4)
        - ((gy2 + 99) // 100)
        + ((gy2 + 399) // 400)
        + gd
        + g_d_m[gm - 1]
    )
    jy = -1595 + (33 * (days // 12053))
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365

    if days < 186:
        jm = 1 + (days // 31)
        jd = 1 + (days % 31)
    else:
        jm = 7 + ((days - 186) // 30)
        jd = 1 + ((days - 186) % 30)

    return JalaliDate(year=jy, month=jm, day=jd)


def jalali_to_gregorian(jy: int, jm: int, jd: int) -> date:
    """Convert Jalali (jy, jm, jd) to Python Gregorian date."""
    validate_jalali_date(jy, jm, jd)

    jy_adj = jy + 1595
    days = (
        -355668
        + (365 * jy_adj)
        + ((jy_adj // 33) * 8)
        + (((jy_adj % 33) + 3) // 4)
        + jd
        + ((jm - 1) * 31 if jm < 7 else ((jm - 7) * 30) + 186)
    )
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1

    is_g_leap = (gy % 4 == 0 and gy % 100 != 0) or (gy % 400 == 0)
    sal_a = (0, 31, 29 if is_g_leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    gm = 0
    while gm < 13 and gd > sal_a[gm]:
        gd -= sal_a[gm]
        gm += 1
    return date(gy, gm, gd)


def date_to_jalali(d: date) -> JalaliDate:
    """Convert a Python Gregorian date to JalaliDate."""
    return gregorian_to_jalali(d.year, d.month, d.day)


def parse_jalali_str(value: str) -> JalaliDate:
    """Parse 'YYYY/MM/DD' or 'YYYY-MM-DD' Jalali date string."""
    cleaned = value.strip().replace("-", "/")
    parts = cleaned.split("/")
    if len(parts) != 3:
        raise ValidationError(f"Invalid Jalali date format '{value}'. Expected YYYY/MM/DD.")
    try:
        jy, jm, jd = int(parts[0]), int(parts[1]), int(parts[2])
    except ValueError as exc:
        raise ValidationError(f"Invalid Jalali date digits '{value}'.") from exc
    return JalaliDate(jy, jm, jd)


def format_jalali(d: date | JalaliDate, lang: str = "fa", include_weekday: bool = False) -> str:
    """Format a date in Jalali readable form."""
    if isinstance(d, JalaliDate):
        jdate = d
        gdate = d.to_gregorian()
    else:
        gdate = d
        jdate = date_to_jalali(d)

    month_name = JALALI_MONTHS_FA[jdate.month - 1] if lang == "fa" else JALALI_MONTHS_EN[jdate.month - 1]
    base = f"{jdate.day} {month_name} {jdate.year}"
    if include_weekday:
        wk_key = lifeos_weekday(gdate)
        wk_label = WEEKDAY_NAMES_FA[wk_key] if lang == "fa" else WEEKDAY_NAMES_EN[wk_key]
        return f"{wk_label}، {base}" if lang == "fa" else f"{wk_label}, {base}"
    return base


def saturday_week_bounds(d: date) -> tuple[date, date]:
    """Return (saturday_start, friday_end) for the week containing date d."""
    # Python weekday: Mon=0..Fri=4, Sat=5, Sun=6
    offset_from_saturday = (d.weekday() - 5) % 7
    week_start = d - timedelta(days=offset_from_saturday)
    week_end = week_start + timedelta(days=6)
    return week_start, week_end


def dual_date_info(d_or_dt: date | datetime | str, tz_name: str = DEFAULT_TIMEZONE) -> dict:
    """Return synchronized Jalali + Gregorian calendar metadata for UI & API responses."""
    if isinstance(d_or_dt, str):
        local_dt = utc_to_local(d_or_dt, tz_name)
        gdate = local_dt.date()
        time_str = local_dt.strftime("%H:%M:%S")
    elif isinstance(d_or_dt, datetime):
        local_dt = utc_to_local(d_or_dt, tz_name) if d_or_dt.tzinfo else d_or_dt
        gdate = local_dt.date()
        time_str = local_dt.strftime("%H:%M:%S")
    else:
        gdate = d_or_dt
        time_str = None

    jdate = date_to_jalali(gdate)
    wk_key = lifeos_weekday(gdate)
    week_start, week_end = saturday_week_bounds(gdate)
    week_start_j = date_to_jalali(week_start)
    week_end_j = date_to_jalali(week_end)

    return {
        "timezone": tz_name,
        "local_time": time_str,
        "weekday": {
            "key": wk_key,
            "fa": WEEKDAY_NAMES_FA[wk_key],
            "en": WEEKDAY_NAMES_EN[wk_key],
        },
        "gregorian": {
            "year": gdate.year,
            "month": gdate.month,
            "day": gdate.day,
            "iso": gdate.isoformat(),
            "month_name": GREGORIAN_MONTHS_EN[gdate.month - 1],
            "formatted": f"{gdate.day} {GREGORIAN_MONTHS_EN[gdate.month - 1]} {gdate.year}",
        },
        "jalali": {
            "year": jdate.year,
            "month": jdate.month,
            "day": jdate.day,
            "iso": jdate.isoformat(),
            "slash": jdate.slash_format(),
            "is_leap_year": is_jalali_leap(jdate.year),
            "month_name_fa": JALALI_MONTHS_FA[jdate.month - 1],
            "month_name_en": JALALI_MONTHS_EN[jdate.month - 1],
            "formatted_fa": format_jalali(jdate, lang="fa", include_weekday=False),
            "formatted_en": format_jalali(jdate, lang="en", include_weekday=False),
        },
        "week": {
            "starts_on": "saturday",
            "gregorian_start": week_start.isoformat(),
            "gregorian_end": week_end.isoformat(),
            "jalali_start": week_start_j.slash_format(),
            "jalali_end": week_end_j.slash_format(),
        },
    }
