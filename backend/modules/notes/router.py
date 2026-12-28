"""Notes schemas, service, and router for /api/notes."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field, field_validator

from backend.core.database import DatabaseManager, new_id, utc_now_iso
from backend.core.exceptions import NotFoundError, ValidationError
from backend.modules.auth.dependencies import require_active_session
from backend.modules.auth.service import AuthenticatedSession
from backend.modules.tasks.repository import ensure_foreign_refs_exist


class NoteCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    content: str = Field(default="", max_length=50000)
    category_id: str | None = None
    tags: list[str] = Field(default_factory=list)
    linked_task_id: str | None = None
    linked_project_id: str | None = None
    linked_goal_id: str | None = None
    linked_event_id: str | None = None
    is_pinned: bool = False

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Note title cannot be empty.")
        return cleaned


class NoteUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    content: str | None = Field(default=None, max_length=50000)
    category_id: str | None = None
    tags: list[str] | None = None
    linked_task_id: str | None = None
    linked_project_id: str | None = None
    linked_goal_id: str | None = None
    linked_event_id: str | None = None
    is_pinned: bool | None = None


def _clean_tags(raw: list[str]) -> list[str]:
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in raw:
        val = item.strip()
        if val and val.lower() not in seen:
            seen.add(val.lower())
            cleaned.append(val)
    return cleaned


def _ensure_note_links_exist(
    conn,
    *,
    category_id: str | None,
    task_id: str | None,
    project_id: str | None,
    goal_id: str | None,
    event_id: str | None,
) -> None:
    ensure_foreign_refs_exist(
        conn,
        category_id=category_id,
        goal_id=goal_id,
        project_id=project_id,
    )
    if task_id is not None:
        if conn.execute("SELECT id FROM tasks WHERE id = ?;", (task_id,)).fetchone() is None:
            raise NotFoundError(f"Task '{task_id}' not found.", code="task_not_found")
    if event_id is not None:
        if conn.execute("SELECT id FROM events WHERE id = ?;", (event_id,)).fetchone() is None:
            raise NotFoundError(f"Event '{event_id}' not found.", code="event_not_found")


class NoteService:
    """Manages notes, tags, entity links, and search."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def _hydrate_notes(self, conn, rows: list) -> list[dict[str, Any]]:
        if not rows:
            return []
        note_ids = [r["id"] for r in rows]
        ph = ",".join("?" for _ in note_ids)

        cat_map = {r["id"]: dict(r) for r in conn.execute("SELECT id, name, color FROM categories;").fetchall()}
        task_map = {r["id"]: r["title"] for r in conn.execute("SELECT id, title FROM tasks;").fetchall()}
        proj_map = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM projects;").fetchall()}
        goal_map = {r["id"]: r["title"] for r in conn.execute("SELECT id, title FROM goals;").fetchall()}
        event_map = {r["id"]: r["title"] for r in conn.execute("SELECT id, title FROM events;").fetchall()}

        att_by_note: dict[str, list[dict[str, Any]]] = {nid: [] for nid in note_ids}
        for a in conn.execute(
            f"SELECT * FROM attachments WHERE entity_type = 'note' AND entity_id IN ({ph}) ORDER BY created_at DESC;",
            note_ids,
        ).fetchall():
            att_by_note[a["entity_id"]].append(
                {
                    "id": a["id"],
                    "original_filename": a["original_filename"],
                    "storage_mode": a["storage_mode"],
                    "mime_type": a["mime_type"],
                    "file_size_bytes": a["file_size_bytes"],
                }
            )

        results: list[dict[str, Any]] = []
        for r in rows:
            cat = cat_map.get(r["category_id"]) if r["category_id"] else None
            try:
                tags = json.loads(r["tags_json"])
            except (json.JSONDecodeError, TypeError):
                tags = []
            results.append(
                {
                    "id": r["id"],
                    "title": r["title"],
                    "content": r["content"],
                    "category_id": r["category_id"],
                    "category_name": cat["name"] if cat else None,
                    "category_color": cat["color"] if cat else None,
                    "tags": tags,
                    "linked_task_id": r["linked_task_id"],
                    "linked_task_title": task_map.get(r["linked_task_id"]) if r["linked_task_id"] else None,
                    "linked_project_id": r["linked_project_id"],
                    "linked_project_name": proj_map.get(r["linked_project_id"]) if r["linked_project_id"] else None,
                    "linked_goal_id": r["linked_goal_id"],
                    "linked_goal_title": goal_map.get(r["linked_goal_id"]) if r["linked_goal_id"] else None,
                    "linked_event_id": r["linked_event_id"],
                    "linked_event_title": event_map.get(r["linked_event_id"]) if r["linked_event_id"] else None,
                    "is_pinned": bool(r["is_pinned"]),
                    "attachments": att_by_note[r["id"]],
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                }
            )
        return results

    def list_notes(
        self,
        *,
        search: str | None = None,
        category_id: str | None = None,
        tag: str | None = None,
        linked_task_id: str | None = None,
        linked_project_id: str | None = None,
        linked_goal_id: str | None = None,
        linked_event_id: str | None = None,
        pinned_only: bool = False,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if search:
            q = f"%{search.strip()}%"
            clauses.append("(title LIKE ? OR content LIKE ? OR tags_json LIKE ?)")
            params.extend([q, q, q])
        if category_id:
            clauses.append("category_id = ?")
            params.append(category_id)
        if linked_task_id:
            clauses.append("linked_task_id = ?")
            params.append(linked_task_id)
        if linked_project_id:
            clauses.append("linked_project_id = ?")
            params.append(linked_project_id)
        if linked_goal_id:
            clauses.append("linked_goal_id = ?")
            params.append(linked_goal_id)
        if linked_event_id:
            clauses.append("linked_event_id = ?")
            params.append(linked_event_id)
        if pinned_only:
            clauses.append("is_pinned = 1")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.db.connection() as conn:
            rows = conn.execute(
                f"SELECT * FROM notes {where_sql} ORDER BY is_pinned DESC, updated_at DESC;",
                params,
            ).fetchall()
            notes = self._hydrate_notes(conn, rows)

        if tag:
            target = tag.strip().lower()
            notes = [n for n in notes if any(t.lower() == target for t in n["tags"])]
        return notes

    def get_note(self, note_id: str) -> dict[str, Any]:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM notes WHERE id = ?;", (note_id,)).fetchone()
            if row is None:
                raise NotFoundError(f"Note '{note_id}' not found.", code="note_not_found")
            return self._hydrate_notes(conn, [row])[0]

    def create_note(self, payload: NoteCreateRequest) -> dict[str, Any]:
        note_id = new_id()
        now_iso = utc_now_iso()
        tags = _clean_tags(payload.tags)

        with self.db.transaction() as conn:
            _ensure_note_links_exist(
                conn,
                category_id=payload.category_id,
                task_id=payload.linked_task_id,
                project_id=payload.linked_project_id,
                goal_id=payload.linked_goal_id,
                event_id=payload.linked_event_id,
            )
            conn.execute(
                """
                INSERT INTO notes (
                    id, title, content, category_id, tags_json,
                    linked_task_id, linked_project_id, linked_goal_id, linked_event_id,
                    is_pinned, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    note_id,
                    payload.title,
                    payload.content,
                    payload.category_id,
                    json.dumps(tags, ensure_ascii=False),
                    payload.linked_task_id,
                    payload.linked_project_id,
                    payload.linked_goal_id,
                    payload.linked_event_id,
                    1 if payload.is_pinned else 0,
                    now_iso,
                    now_iso,
                ),
            )
            row = conn.execute("SELECT * FROM notes WHERE id = ?;", (note_id,)).fetchone()
            return self._hydrate_notes(conn, [row])[0]

    def update_note(self, note_id: str, payload: NoteUpdateRequest) -> dict[str, Any]:
        patch = payload.model_dump(exclude_unset=True)
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            existing = conn.execute("SELECT * FROM notes WHERE id = ?;", (note_id,)).fetchone()
            if existing is None:
                raise NotFoundError(f"Note '{note_id}' not found.", code="note_not_found")
            merged = dict(existing)

            if "title" in patch and patch["title"] is not None:
                cleaned = patch["title"].strip()
                if not cleaned:
                    raise ValidationError("Note title cannot be empty.")
                patch["title"] = cleaned
            if "tags" in patch and patch["tags"] is not None:
                patch["tags_json"] = json.dumps(_clean_tags(patch.pop("tags")), ensure_ascii=False)
            if "is_pinned" in patch and patch["is_pinned"] is not None:
                patch["is_pinned"] = 1 if patch["is_pinned"] else 0
            merged.update(patch)

            _ensure_note_links_exist(
                conn,
                category_id=patch.get("category_id"),
                task_id=patch.get("linked_task_id"),
                project_id=patch.get("linked_project_id"),
                goal_id=patch.get("linked_goal_id"),
                event_id=patch.get("linked_event_id"),
            )

            conn.execute(
                """
                UPDATE notes SET
                    title = ?, content = ?, category_id = ?, tags_json = ?,
                    linked_task_id = ?, linked_project_id = ?, linked_goal_id = ?, linked_event_id = ?,
                    is_pinned = ?, updated_at = ?
                WHERE id = ?;
                """,
                (
                    merged["title"],
                    merged["content"],
                    merged["category_id"],
                    merged["tags_json"],
                    merged["linked_task_id"],
                    merged["linked_project_id"],
                    merged["linked_goal_id"],
                    merged["linked_event_id"],
                    merged["is_pinned"],
                    now_iso,
                    note_id,
                ),
            )
            row = conn.execute("SELECT * FROM notes WHERE id = ?;", (note_id,)).fetchone()
            return self._hydrate_notes(conn, [row])[0]

    def delete_note(self, note_id: str) -> None:
        with self.db.transaction() as conn:
            found = conn.execute("SELECT id FROM notes WHERE id = ?;", (note_id,)).fetchone()
            if found is None:
                raise NotFoundError(f"Note '{note_id}' not found.", code="note_not_found")
            conn.execute("DELETE FROM notes WHERE id = ?;", (note_id,))


router = APIRouter(prefix="/api/notes", tags=["Notes"])


def _get_service(request: Request) -> NoteService:
    return NoteService(request.app.state.db)


@router.get("")
def list_notes(
    request: Request,
    search: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    tag: str | None = Query(default=None),
    linked_task_id: str | None = Query(default=None),
    linked_project_id: str | None = Query(default=None),
    linked_goal_id: str | None = Query(default=None),
    linked_event_id: str | None = Query(default=None),
    pinned_only: bool = Query(default=False),
    _session: AuthenticatedSession = Depends(require_active_session),
) -> list[dict]:
    return _get_service(request).list_notes(
        search=search,
        category_id=category_id,
        tag=tag,
        linked_task_id=linked_task_id,
        linked_project_id=linked_project_id,
        linked_goal_id=linked_goal_id,
        linked_event_id=linked_event_id,
        pinned_only=pinned_only,
    )


@router.post("", status_code=201)
def create_note(
    payload: NoteCreateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).create_note(payload)


@router.get("/{note_id}")
def get_note(
    note_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).get_note(note_id)


@router.patch("/{note_id}")
@router.put("/{note_id}")
def update_note(
    note_id: str,
    payload: NoteUpdateRequest,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    return _get_service(request).update_note(note_id, payload)


@router.delete("/{note_id}")
def delete_note(
    note_id: str,
    request: Request,
    _session: AuthenticatedSession = Depends(require_active_session),
) -> dict:
    _get_service(request).delete_note(note_id)
    return {"status": "deleted", "id": note_id}
