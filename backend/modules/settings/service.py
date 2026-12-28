"""Settings persistence, validation, and menu customization service."""

from __future__ import annotations

import json
from typing import Any

from backend.core.database import DatabaseManager, utc_now_iso
from backend.core.exceptions import ValidationError
from backend.modules.settings.schemas import (
    VALID_MENU_IDS,
    MenuItemConfig,
    MenuUpdateRequest,
    SettingsPatchRequest,
    SettingsPayload,
)

SECTION_MODELS = (
    "general",
    "appearance",
    "schedule",
    "notifications",
    "reports",
    "security",
    "backup",
    "ai",
)


def default_menu_items() -> list[dict[str, Any]]:
    return [{"id": mid, "visible": True, "order": idx} for idx, mid in enumerate(VALID_MENU_IDS, start=1)]


class SettingsService:
    """Reads and atomically updates typed settings stored in SQLite."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def get_all(self) -> dict[str, Any]:
        with self.db.connection() as conn:
            rows = conn.execute("SELECT key, value_json, section FROM settings;").fetchall()

        grouped: dict[str, dict[str, Any]] = {sec: {} for sec in SECTION_MODELS}
        for row in rows:
            key = row["key"]
            if "." not in key:
                continue
            section, field = key.split(".", 1)
            if section in grouped:
                try:
                    grouped[section][field] = json.loads(row["value_json"])
                except json.JSONDecodeError:
                    continue

        if not grouped["appearance"].get("menu_items"):
            grouped["appearance"]["menu_items"] = default_menu_items()

        validated = SettingsPayload(**grouped)
        return validated.model_dump()

    def get_ui_preferences(self) -> dict[str, Any]:
        """Return safe non-sensitive UI preferences (theme, language, calendar) for shell init."""
        all_settings = self.get_all()
        gen = all_settings["general"]
        app = all_settings["appearance"]
        return {
            "language": gen["language"],
            "direction": "rtl" if gen["language"] == "fa" else "ltr",
            "timezone": gen["timezone"],
            "calendar": gen["calendar"],
            "week_start": gen["week_start"],
            "theme": app["theme"],
            "primary_color": app["primary_color"],
            "font_size": app["font_size"],
        }

    def update_settings(self, patch: SettingsPatchRequest) -> dict[str, Any]:
        current = self.get_all()
        patch_dict = patch.model_dump(exclude_none=True)

        merged: dict[str, dict[str, Any]] = {}
        for section in SECTION_MODELS:
            section_current = dict(current[section])
            if section in patch_dict:
                section_patch = patch_dict[section]
                if section == "appearance" and "menu_items" in section_patch:
                    validated_menu = MenuUpdateRequest(menu_items=section_patch["menu_items"])
                    section_patch = dict(section_patch)
                    section_patch["menu_items"] = [m.model_dump() for m in validated_menu.menu_items]
                elif section == "ai" and isinstance(section_patch.get("data_scopes"), dict):
                    merged_scopes = dict(section_current.get("data_scopes") or {})
                    merged_scopes.update(section_patch["data_scopes"])
                    section_patch = dict(section_patch)
                    section_patch["data_scopes"] = merged_scopes
                section_current.update(section_patch)
            merged[section] = section_current

        try:
            validated = SettingsPayload(**merged)
        except Exception as exc:
            raise ValidationError(f"Invalid settings update: {exc}", code="invalid_settings") from exc

        validated_dict = validated.model_dump()
        now_iso = utc_now_iso()

        with self.db.transaction() as conn:
            for section in SECTION_MODELS:
                for field, value in validated_dict[section].items():
                    key = f"{section}.{field}"
                    conn.execute(
                        """
                        INSERT INTO settings (key, value_json, section, updated_at)
                        VALUES (?, ?, ?, ?)
                        ON CONFLICT(key) DO UPDATE SET
                            value_json = excluded.value_json,
                            section = excluded.section,
                            updated_at = excluded.updated_at;
                        """,
                        (key, json.dumps(value, ensure_ascii=False), section, now_iso),
                    )

        return validated_dict

    def update_menu(self, payload: MenuUpdateRequest) -> list[dict[str, Any]]:
        updated = self.update_settings(
            SettingsPatchRequest(
                appearance={"menu_items": [item.model_dump() for item in payload.menu_items]}
            )
        )
        return updated["appearance"]["menu_items"]
