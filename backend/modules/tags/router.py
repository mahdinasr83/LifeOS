"""Tag schemas, service, and router for /api/tags."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, field_validator

from backend.core.database import DatabaseManager, new_id, utc_now_iso
from backend.core.exceptions import NotFoundError
from backend.modules.auth.dependencies import require_active_session
from backend.modules.auth.service import AuthenticatedSession

HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


class TagCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    color: str = "#64748b"

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Tag name cannot be empty.")
        return cleaned

    @field_validator("color")
    @classmethod
    def check_color(cls, value: str) -> str:
        if not HEX_COLOR_RE.match(value):
            raise ValueError("color must be a 6-digit hex code.")
        return value.lower()


class TagResponse(BaseModel):
    id: str
    name: str
    color: str
    usage_count: int = 0
    created_at: str
    updated_at: str


class TagService:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_tags(self) -> list[dict]:
        with self.db.connection() as conn:
            rows = conn.execute(
                """
                SELECT t.id, t.name, t.color, t.created_at, t.updated_at,
                       COUNT(tt.task_id) AS usage_count
                FROM tags t
                LEFT JOIN task_tags tt ON tt.tag_id = t.id
                GROUP BY t.id
                ORDER BY t.name ASC;
                """
            ).fetchall()
        return [dict(r) for r in rows]

    def get_or_create_tag(self, conn, name: str, color: str = "#64748b") -> dict:
        cleaned = name.strip()
        existing = conn.execute(
            "SELECT id, name, color, created_at, updated_at FROM tags WHERE LOWER(name) = LOWER(?);",
            (cleaned,),
        ).fetchone()
        if existing is not None:
            return dict(existing)

        tag_id = new_id()
        now_iso = utc_now_iso()
        conn.execute(
            "INSERT INTO tags (id, name, color, created_at, updated_at) VALUES (?, ?, ?, ?, ?);",
            (tag_id, cleaned, color, now_iso, now_iso),
        )
        return {
            "id": tag_id,
            "name": cleaned,
            "color": color,
            "created_at": now_iso,
            "updated_at": now_iso,
        }

    def create_tag(self, payload: TagCreateRequest) -> dict:
        with self.db.transaction() as conn:
            tag = self.get_or_create_tag(conn, payload.name, payload.color)
            count_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM task_tags WHERE tag_id = ?;", (tag["id"],)
            ).fetchone()
            tag["usage_count"] = count_row["cnt"] if count_row else 0
            return tag

    def delete_tag(self, tag_id: str) -> None:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT id FROM tags WHERE id = ?;", (tag_id,)).fetchone()
            if row is None:
                raise NotFoundError(f"Tag '{tag_id}' not found.", code="tag_not_found")
            conn.execute("DELETE FROM tags WHERE id = ?;", (tag_id,))


router = APIRouter(prefix="/api/tags", tags=["Tags"])


@router.get("", response_model=list[TagResponse])
def list_tags(
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return TagService(request.app.state.db).list_tags()


@router.post("", response_model=TagResponse, status_code=201)
def create_tag(
    payload: TagCreateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return TagService(request.app.state.db).create_tag(payload)


@router.delete("/{tag_id}")
def delete_tag(
    tag_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    TagService(request.app.state.db).delete_tag(tag_id)
    return {"status": "deleted", "id": tag_id}
