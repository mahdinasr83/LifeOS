"""Isolated demo data helper ensuring sample records never enter the real user database."""

from __future__ import annotations

from backend.config import Settings
from backend.core.exceptions import ValidationError


def assert_demo_mode(settings: Settings) -> None:
    """Guard preventing demo seed scripts from writing into real user storage."""
    if not settings.demo_mode and settings.env != "test":
        raise ValidationError(
            "Sample data can only be loaded when LIFEOS_DEMO_MODE=true or inside test environments.",
            code="demo_mode_required",
        )
