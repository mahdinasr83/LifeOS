"""Bilingual (Persian & English) deterministic Natural Language Parser & task breakdown helper."""

from __future__ import annotations

import re
from datetime import datetime, time, timedelta
from typing import Any

from backend.core.timezone import DEFAULT_TIMEZONE, format_utc_iso, now_in_timezone, resolve_timezone

_PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def normalize_digits(text: str) -> str:
    return text.translate(_PERSIAN_DIGITS)


def parse_natural_language_locally(
    text: str,
    *,
    target_hint: str = "auto",
    tz_name: str = DEFAULT_TIMEZONE,
) -> dict[str, Any]:
    """Extract structured Task, Event, or Note proposal deterministically from FA/EN text."""
    normalized = normalize_digits(text).strip()
    lowered = normalized.lower()

    # Determine entity kind
    if target_hint in {"task", "event", "note"}:
        entity_type = target_hint
    elif any(
        kw in lowered
        for kw in ("یادداشت", "نوت", "note:", "remember:", "خلاصه")
    ):
        entity_type = "note"
    elif any(
        kw in lowered
        for kw in ("جلسه", "رویداد", "قرار", "meeting", "appointment", "event", "call with")
    ):
        entity_type = "event"
    else:
        entity_type = "task"

    # Priority detection
    priority = "medium"
    if any(kw in lowered for kw in ("فوری", "اورژانسی", "اساسی", "urgent", "asap", "critical")):
        priority = "urgent"
    elif any(kw in lowered for kw in ("مهم", "ضروری", "high", "important")):
        priority = "high"
    elif any(kw in lowered for kw in ("کم‌اهمیت", "فرعی", "low", "later")):
        priority = "low"

    # Category heuristic (matching PRD defaults)
    category_id: str | None = None
    if any(kw in lowered for kw in ("کار", "شرکت", "جلسه", "پروژه کاری", "work", "client", "office", "meeting")):
        category_id = "cat_work"
    elif any(kw in lowered for kw in ("دانشگاه", "درس", "کلاس", "امتحان", "پایان‌نامه", "مقاله", "study", "thesis", "exam")):
        category_id = "cat_study"
    elif any(kw in lowered for kw in ("ورزش", "خرید", "دکتر", "خانه", "خانواده", "personal", "gym", "doctor")):
        category_id = "cat_personal"
    elif any(kw in lowered for kw in ("یادگیری", "پروژه جانبی", "کدنویسی", "گیت‌هاب", "learning", "side project")):
        category_id = "cat_projects"

    # Duration parsing
    estimated_minutes: int | None = None
    m_min = re.search(r"(\d{1,3})\s*(?:دقیقه|min|mins|minute|minutes)", lowered)
    m_hr = re.search(r"(\d{1,2})\s*(?:ساعت|hr|hrs|hour|hours)", lowered)
    if m_min:
        estimated_minutes = max(5, min(720, int(m_min.group(1))))
    elif m_hr:
        estimated_minutes = max(15, min(720, int(m_hr.group(1)) * 60))

    # Relative day + clock time parsing in local timezone
    tz = resolve_timezone(tz_name)
    now_local = now_in_timezone(tz_name)
    target_date = now_local.date()
    date_explicit = False
    if "پس‌فردا" in lowered or "پس فردا" in lowered or "day after tomorrow" in lowered:
        target_date = target_date + timedelta(days=2)
        date_explicit = True
    elif "فردا" in lowered or "tomorrow" in lowered:
        target_date = target_date + timedelta(days=1)
        date_explicit = True
    elif "امروز" in lowered or "today" in lowered:
        date_explicit = True

    parsed_hour: int | None = None
    parsed_minute = 0
    m_clock = re.search(r"(?:ساعت|at)?\s*\b(\d{1,2})[:.](\d{2})\s*(am|pm)?\b", lowered)
    m_hour = re.search(r"(?:ساعت|at)\s*(\d{1,2})\s*(صبح|عصر|شب|am|pm)?", lowered)
    if m_clock:
        parsed_hour = int(m_clock.group(1))
        parsed_minute = int(m_clock.group(2))
        meridiem = m_clock.group(3)
        if meridiem == "pm" and parsed_hour < 12:
            parsed_hour += 12
        elif meridiem == "am" and parsed_hour == 12:
            parsed_hour = 0
    elif m_hour:
        parsed_hour = int(m_hour.group(1))
        meridiem = m_hour.group(2)
        if meridiem in {"عصر", "شب", "pm"} and parsed_hour < 12:
            parsed_hour += 12
        elif meridiem in {"صبح", "am"} and parsed_hour == 12:
            parsed_hour = 0

    start_at_utc: str | None = None
    end_at_utc: str | None = None
    deadline_utc: str | None = None
    if parsed_hour is not None and 0 <= parsed_hour <= 23 and 0 <= parsed_minute <= 59:
        start_local = datetime.combine(target_date, time(parsed_hour, parsed_minute), tzinfo=tz)
        if start_local < now_local and not date_explicit:
            start_local += timedelta(days=1)
        duration = estimated_minutes or 60
        end_local = start_local + timedelta(minutes=duration)
        if entity_type == "event":
            start_at_utc = format_utc_iso(start_local)
            end_at_utc = format_utc_iso(end_local)
        else:
            deadline_utc = format_utc_iso(start_local)
    elif date_explicit and entity_type == "task":
        deadline_local = datetime.combine(target_date, time(18, 0), tzinfo=tz)
        deadline_utc = format_utc_iso(deadline_local)
    elif date_explicit and entity_type == "event":
        start_local = datetime.combine(target_date, time(10, 0), tzinfo=tz)
        end_local = start_local + timedelta(minutes=estimated_minutes or 60)
        start_at_utc = format_utc_iso(start_local)
        end_at_utc = format_utc_iso(end_local)

    clean_title = re.sub(r"^(?:یادداشت|نوت|note:|remember:)\s*", "", normalized, flags=re.IGNORECASE).strip()
    if len(clean_title) > 120:
        clean_title = clean_title[:117].rstrip() + "..."

    payload: dict[str, Any] = {
        "entity_type": entity_type,
        "title": clean_title,
        "category_id": category_id,
    }
    if entity_type == "task":
        payload.update(
            {
                "description": normalized if len(normalized) > len(clean_title) else "",
                "priority": priority,
                "estimated_minutes": estimated_minutes or 30,
                "deadline_utc": deadline_utc,
            }
        )
    elif entity_type == "event":
        if start_at_utc is None:
            fallback_start = datetime.combine(target_date + timedelta(days=1), time(10, 0), tzinfo=tz)
            start_at_utc = format_utc_iso(fallback_start)
            end_at_utc = format_utc_iso(fallback_start + timedelta(minutes=estimated_minutes or 60))
        payload.update(
            {
                "start_at_utc": start_at_utc,
                "end_at_utc": end_at_utc,
                "is_fixed": True,
            }
        )
    else:
        payload["content"] = normalized

    return payload


def suggest_subtasks_offline(title: str, description: str, language: str = "fa") -> list[str]:
    """Produce deterministic structured subtask suggestions when AI is offline."""
    parts = [p.strip() for p in re.split(r"[,،؛;\n]+", description or "") if p.strip()]
    if len(parts) >= 2:
        return parts[:6]
    if language == "en":
        return [
            f"Clarify scope and inputs for: {title}",
            f"Execute core deliverable: {title}",
            f"Review, test, and finalize: {title}",
        ]
    return [
        f"شفاف‌سازی نیازمندی‌ها و پیش‌نیازهای «{title}»",
        f"انجام بخش اصلی و اجرایی «{title}»",
        f"بازبینی نهایی و کنترل کیفیت «{title}»",
    ]
