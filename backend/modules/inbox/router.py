"""Inbox schemas, service, and router for /api/inbox."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field, field_validator

from backend.core.database import DatabaseManager, new_id, utc_now_iso
from backend.core.exceptions import ConflictError, NotFoundError, ValidationError
from backend.core.timezone import format_utc_iso, parse_utc_iso
from backend.modules.auth.dependencies import require_active_session
from backend.modules.auth.service import AuthenticatedSession
from backend.modules.tasks.repository import ensure_foreign_refs_exist

InboxItemType = Literal["task", "note", "idea", "event", "goal"]
InboxStatus = Literal["unprocessed", "converted", "archived"]
ConvertTargetType = Literal["task", "note", "event", "goal"]


class InboxCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    content: str = Field(default="", max_length=10000)
    item_type: InboxItemType = "note"

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Inbox item title cannot be empty.")
        return cleaned


class InboxUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    content: str | None = Field(default=None, max_length=10000)
    item_type: InboxItemType | None = None
    status: InboxStatus | None = None


class InboxConvertRequest(BaseModel):
    target_type: ConvertTargetType
    category_id: str | None = None
    priority: Literal["low", "medium", "high", "urgent"] = "medium"
    deadline_utc: str | None = None
    horizon: Literal["short_term", "mid_term", "long_term"] = "short_term"
    start_at_utc: str | None = None
    end_at_utc: str | None = None


def _format_inbox(row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "content": row["content"],
        "item_type": row["item_type"],
        "status": row["status"],
        "converted_entity_type": row["converted_entity_type"],
        "converted_entity_id": row["converted_entity_id"],
        "ai_suggested_category_id": row["ai_suggested_category_id"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


class InboxService:
    """Manages quick-capture inbox items and atomic conversion into structured entities."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_items(
        self,
        *,
        status: str | None = None,
        item_type: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if item_type:
            clauses.append("item_type = ?")
            params.append(item_type)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.db.connection() as conn:
            rows = conn.execute(
                f"SELECT * FROM inbox_items {where_sql} ORDER BY created_at DESC;",
                params,
            ).fetchall()
            return [_format_inbox(r) for r in rows]

    def create_item(self, payload: InboxCreateRequest) -> dict[str, Any]:
        item_id = new_id()
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO inbox_items (
                    id, title, content, item_type, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'unprocessed', ?, ?);
                """,
                (item_id, payload.title, payload.content.strip(), payload.item_type, now_iso, now_iso),
            )
            row = conn.execute("SELECT * FROM inbox_items WHERE id = ?;", (item_id,)).fetchone()
            return _format_inbox(row)

    def update_item(self, item_id: str, payload: InboxUpdateRequest) -> dict[str, Any]:
        patch = payload.model_dump(exclude_unset=True)
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            existing = conn.execute("SELECT * FROM inbox_items WHERE id = ?;", (item_id,)).fetchone()
            if existing is None:
                raise NotFoundError(f"Inbox item '{item_id}' not found.", code="inbox_item_not_found")
            merged = dict(existing)
            if "title" in patch and patch["title"] is not None:
                patch["title"] = patch["title"].strip()
                if not patch["title"]:
                    raise ValidationError("Inbox item title cannot be empty.")
            if "content" in patch and patch["content"] is not None:
                patch["content"] = patch["content"].strip()
            merged.update(patch)
            conn.execute(
                """
                UPDATE inbox_items SET title = ?, content = ?, item_type = ?, status = ?, updated_at = ?
                WHERE id = ?;
                """,
                (merged["title"], merged["content"], merged["item_type"], merged["status"], now_iso, item_id),
            )
            row = conn.execute("SELECT * FROM inbox_items WHERE id = ?;", (item_id,)).fetchone()
            return _format_inbox(row)

    def delete_item(self, item_id: str) -> None:
        with self.db.transaction() as conn:
            found = conn.execute("SELECT id FROM inbox_items WHERE id = ?;", (item_id,)).fetchone()
            if found is None:
                raise NotFoundError(f"Inbox item '{item_id}' not found.", code="inbox_item_not_found")
            conn.execute("DELETE FROM inbox_items WHERE id = ?;", (item_id,))

    def convert_item(self, item_id: str, payload: InboxConvertRequest) -> dict[str, Any]:
        now_iso = utc_now_iso()
        created_id = new_id()

        with self.db.transaction() as conn:
            item = conn.execute("SELECT * FROM inbox_items WHERE id = ?;", (item_id,)).fetchone()
            if item is None:
                raise NotFoundError(f"Inbox item '{item_id}' not found.", code="inbox_item_not_found")
            if item["status"] == "converted":
                raise ConflictError("Inbox item has already been converted.", code="already_converted")

            ensure_foreign_refs_exist(conn, category_id=payload.category_id)
            deadline_iso = (
                format_utc_iso(parse_utc_iso(payload.deadline_utc)) if payload.deadline_utc else None
            )

            if payload.target_type == "task":
                conn.execute(
                    """
                    INSERT INTO tasks (
                        id, title, description, category_id, status, priority, deadline_utc,
                        actual_minutes, is_archived, sort_order, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, 'pending', ?, ?, 0, 0, 0, ?, ?);
                    """,
                    (
                        created_id,
                        item["title"],
                        item["content"],
                        payload.category_id,
                        payload.priority,
                        deadline_iso,
                        now_iso,
                        now_iso,
                    ),
                )
            elif payload.target_type == "note":
                conn.execute(
                    """
                    INSERT INTO notes (
                        id, title, content, category_id, tags_json, is_pinned, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, '[]', 0, ?, ?);
                    """,
                    (created_id, item["title"], item["content"], payload.category_id, now_iso, now_iso),
                )
            elif payload.target_type == "goal":
                conn.execute(
                    """
                    INSERT INTO goals (
                        id, title, description, horizon, category_id, deadline_utc, status,
                        manual_progress, computed_progress, weight_manual, weight_tasks,
                        weight_milestones, importance_weight, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 'active', 0.0, 0.0, 0.2, 0.4, 0.4, 3, ?, ?);
                    """,
                    (
                        created_id,
                        item["title"],
                        item["content"],
                        payload.horizon,
                        payload.category_id,
                        deadline_iso,
                        now_iso,
                        now_iso,
                    ),
                )
            elif payload.target_type == "event":
                if not payload.start_at_utc or not payload.end_at_utc:
                    raise ValidationError(
                        "Converting to an event requires start_at_utc and end_at_utc.",
                        code="missing_event_window",
                    )
                s_dt = parse_utc_iso(payload.start_at_utc)
                e_dt = parse_utc_iso(payload.end_at_utc)
                if e_dt <= s_dt:
                    raise ValidationError("Event end_at_utc must be after start_at_utc.")
                conn.execute(
                    """
                    INSERT INTO events (
                        id, title, description, category_id, start_at_utc, end_at_utc,
                        all_day, is_fixed, location, recurrence_json, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 0, 1, '', '{}', ?, ?);
                    """,
                    (
                        created_id,
                        item["title"],
                        item["content"],
                        payload.category_id,
                        format_utc_iso(s_dt),
                        format_utc_iso(e_dt),
                        now_iso,
                        now_iso,
                    ),
                )

            conn.execute(
                """
                UPDATE inbox_items
                SET status = 'converted', converted_entity_type = ?, converted_entity_id = ?, updated_at = ?
                WHERE id = ?;
                """,
                (payload.target_type, created_id, now_iso, item_id),
            )
            updated_row = conn.execute("SELECT * FROM inbox_items WHERE id = ?;", (item_id,)).fetchone()
            return {
                "inbox_item": _format_inbox(updated_row),
                "converted_entity_type": payload.target_type,
                "converted_entity_id": created_id,
            }


router = APIRouter(prefix="/api/inbox", tags=["Inbox"])


def _get_service(request: Request) -> InboxService:
    return InboxService(request.app.state.db)


@router.get("")
def list_inbox(
    request: Request,
    status: InboxStatus | None = Query(default=None),
    item_type: InboxItemType | None = Query(default=None),
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).list_items(status=status, item_type=item_type)


@router.post("", status_code=201)
def create_inbox_item(
    payload: InboxCreateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).create_item(payload)


@router.patch("/{item_id}")
@router.put("/{item_id}")
def update_inbox_item(
    item_id: str,
    payload: InboxUpdateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).update_item(item_id, payload)


@router.delete("/{item_id}")
def delete_inbox_item(
    item_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    _get_service(request).delete_item(item_id)
    return {"status": "deleted", "id": item_id}


@router.post("/{item_id}/convert")
def convert_inbox_item(
    item_id: str,
    payload: InboxConvertRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).convert_item(item_id, payload)
