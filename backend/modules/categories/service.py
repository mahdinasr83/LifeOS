"""Service layer for life categories CRUD."""

from __future__ import annotations

import json
import re
from typing import Any

from backend.core.database import DatabaseManager, new_id, utc_now_iso
from backend.core.exceptions import ConflictError, NotFoundError
from backend.modules.categories.schemas import CategoryCreateRequest, CategoryUpdateRequest

_SLUG_CLEAN_RE = re.compile(r"[^a-z0-9]+")


def _row_to_category(row) -> dict[str, Any]:
    try:
        settings = json.loads(row["settings_json"])
    except (json.JSONDecodeError, TypeError):
        settings = {}
    return {
        "id": row["id"],
        "name": row["name"],
        "name_en": row["name_en"],
        "slug": row["slug"],
        "color": row["color"],
        "icon": row["icon"],
        "description": row["description"],
        "settings": settings,
        "is_default": bool(row["is_default"]),
        "sort_order": row["sort_order"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _generate_slug(name_en: str, name: str, fallback_id: str) -> str:
    candidate = _SLUG_CLEAN_RE.sub("-", (name_en or name).strip().lower()).strip("-")
    if not candidate:
        return f"cat-{fallback_id[:8]}"
    return candidate


class CategoryService:
    """Manages default and custom life categories."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_categories(self) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM categories ORDER BY sort_order ASC, name ASC;"
            ).fetchall()
        return [_row_to_category(r) for r in rows]

    def get_category(self, category_id: str) -> dict[str, Any]:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM categories WHERE id = ?;", (category_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"Category '{category_id}' not found.", code="category_not_found")
        return _row_to_category(row)

    def create_category(self, payload: CategoryCreateRequest) -> dict[str, Any]:
        cat_id = f"cat_{new_id()[:12]}"
        now_iso = utc_now_iso()
        slug = (
            _SLUG_CLEAN_RE.sub("-", payload.slug.strip().lower()).strip("-")
            if payload.slug
            else _generate_slug(payload.name_en, payload.name, cat_id)
        )
        if not slug:
            slug = f"cat-{cat_id[-8:]}"

        with self.db.transaction() as conn:
            dup = conn.execute("SELECT id FROM categories WHERE slug = ?;", (slug,)).fetchone()
            if dup is not None:
                if payload.slug:
                    raise ConflictError(f"Category slug '{slug}' already exists.", code="duplicate_slug")
                slug = f"{slug}-{cat_id[-4:]}"

            conn.execute(
                """
                INSERT INTO categories (
                    id, name, name_en, slug, color, icon, description,
                    settings_json, is_default, sort_order, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?);
                """,
                (
                    cat_id,
                    payload.name,
                    payload.name_en.strip(),
                    slug,
                    payload.color,
                    payload.icon.strip() or "folder",
                    payload.description.strip(),
                    json.dumps(payload.settings, ensure_ascii=False),
                    payload.sort_order,
                    now_iso,
                    now_iso,
                ),
            )
            row = conn.execute("SELECT * FROM categories WHERE id = ?;", (cat_id,)).fetchone()
        return _row_to_category(row)

    def update_category(self, category_id: str, payload: CategoryUpdateRequest) -> dict[str, Any]:
        patch = payload.model_dump(exclude_none=True)
        now_iso = utc_now_iso()

        with self.db.transaction() as conn:
            existing = conn.execute("SELECT * FROM categories WHERE id = ?;", (category_id,)).fetchone()
            if existing is None:
                raise NotFoundError(f"Category '{category_id}' not found.", code="category_not_found")

            name = patch.get("name", existing["name"]).strip()
            name_en = patch.get("name_en", existing["name_en"]).strip()
            color = patch.get("color", existing["color"])
            icon = patch.get("icon", existing["icon"]).strip() or "folder"
            description = patch.get("description", existing["description"]).strip()
            settings_json = (
                json.dumps(patch["settings"], ensure_ascii=False)
                if "settings" in patch
                else existing["settings_json"]
            )
            sort_order = patch.get("sort_order", existing["sort_order"])

            conn.execute(
                """
                UPDATE categories
                SET name = ?, name_en = ?, color = ?, icon = ?, description = ?,
                    settings_json = ?, sort_order = ?, updated_at = ?
                WHERE id = ?;
                """,
                (name, name_en, color, icon, description, settings_json, sort_order, now_iso, category_id),
            )
            updated = conn.execute("SELECT * FROM categories WHERE id = ?;", (category_id,)).fetchone()
        return _row_to_category(updated)

    def delete_category(self, category_id: str) -> None:
        with self.db.transaction() as conn:
            existing = conn.execute("SELECT id FROM categories WHERE id = ?;", (category_id,)).fetchone()
            if existing is None:
                raise NotFoundError(f"Category '{category_id}' not found.", code="category_not_found")
            conn.execute("DELETE FROM categories WHERE id = ?;", (category_id,))
