"""Service layer for simple & advanced Projects."""

from __future__ import annotations

from typing import Any

from backend.core.database import DatabaseManager, new_id, utc_now_iso
from backend.core.exceptions import NotFoundError, ValidationError
from backend.core.progress import recalculate_project_progress_in_tx
from backend.core.timezone import format_utc_iso, parse_utc_iso
from backend.modules.goals.service import _format_project_milestone
from backend.modules.projects.schemas import ProjectCreateRequest, ProjectUpdateRequest
from backend.modules.tasks.repository import ensure_foreign_refs_exist


def _norm_utc(value: str | None) -> str | None:
    if not value:
        return None
    return format_utc_iso(parse_utc_iso(value))


class ProjectService:
    """Manages projects, milestones, and linked tasks/notes/goals."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def _hydrate_projects(self, conn, rows: list) -> list[dict[str, Any]]:
        if not rows:
            return []
        proj_ids = [r["id"] for r in rows]
        ph = ",".join("?" for _ in proj_ids)

        cat_map = {r["id"]: dict(r) for r in conn.execute("SELECT id, name, color FROM categories;").fetchall()}
        goal_map = {r["id"]: r["title"] for r in conn.execute("SELECT id, title FROM goals;").fetchall()}

        ms_by_proj: dict[str, list[dict[str, Any]]] = {pid: [] for pid in proj_ids}
        for m in conn.execute(
            f"SELECT * FROM project_milestones WHERE project_id IN ({ph}) ORDER BY sort_order ASC, created_at ASC;",
            proj_ids,
        ).fetchall():
            ms_by_proj[m["project_id"]].append(_format_project_milestone(m))

        tasks_by_proj: dict[str, list[dict[str, Any]]] = {pid: [] for pid in proj_ids}
        for t in conn.execute(
            f"SELECT id, title, status, priority, project_id, deadline_utc FROM tasks WHERE project_id IN ({ph}) AND is_archived = 0;",
            proj_ids,
        ).fetchall():
            tasks_by_proj[t["project_id"]].append(dict(t))

        notes_count: dict[str, int] = {pid: 0 for pid in proj_ids}
        for n in conn.execute(
            f"SELECT linked_project_id, COUNT(*) AS cnt FROM notes WHERE linked_project_id IN ({ph}) GROUP BY linked_project_id;",
            proj_ids,
        ).fetchall():
            notes_count[n["linked_project_id"]] = int(n["cnt"])

        attachments_count: dict[str, int] = {pid: 0 for pid in proj_ids}
        for a in conn.execute(
            f"SELECT entity_id, COUNT(*) AS cnt FROM attachments WHERE entity_type = 'project' AND entity_id IN ({ph}) GROUP BY entity_id;",
            proj_ids,
        ).fetchall():
            attachments_count[a["entity_id"]] = int(a["cnt"])

        results: list[dict[str, Any]] = []
        for r in rows:
            pid = r["id"]
            cat = cat_map.get(r["category_id"]) if r["category_id"] else None
            tasks = tasks_by_proj[pid]
            results.append(
                {
                    "id": pid,
                    "name": r["name"],
                    "description": r["description"],
                    "category_id": r["category_id"],
                    "category_name": cat["name"] if cat else None,
                    "category_color": cat["color"] if cat else None,
                    "goal_id": r["goal_id"],
                    "goal_title": goal_map.get(r["goal_id"]) if r["goal_id"] else None,
                    "mode": r["mode"],
                    "start_date_utc": r["start_date_utc"],
                    "end_date_utc": r["end_date_utc"],
                    "status": r["status"],
                    "priority": r["priority"],
                    "progress": float(r["progress"]),
                    "milestones": ms_by_proj[pid],
                    "linked_tasks": tasks,
                    "task_summary": {
                        "total": len(tasks),
                        "completed": sum(1 for t in tasks if t["status"] == "completed"),
                    },
                    "notes_count": notes_count[pid],
                    "attachments_count": attachments_count[pid],
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                    "completed_at": r["completed_at"],
                }
            )
        return results

    def list_projects(
        self,
        *,
        mode: str | None = None,
        status: str | None = None,
        priority: str | None = None,
        category_id: str | None = None,
        goal_id: str | None = None,
        search: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if mode:
            clauses.append("mode = ?")
            params.append(mode)
        if status:
            clauses.append("status = ?")
            params.append(status)
        if priority:
            clauses.append("priority = ?")
            params.append(priority)
        if category_id:
            clauses.append("category_id = ?")
            params.append(category_id)
        if goal_id:
            clauses.append("goal_id = ?")
            params.append(goal_id)
        if search:
            q = f"%{search.strip()}%"
            clauses.append("(name LIKE ? OR description LIKE ?)")
            params.extend([q, q])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.db.connection() as conn:
            rows = conn.execute(
                f"SELECT * FROM projects {where_sql} ORDER BY created_at DESC;",
                params,
            ).fetchall()
            return self._hydrate_projects(conn, rows)

    def get_project(self, project_id: str) -> dict[str, Any]:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM projects WHERE id = ?;", (project_id,)).fetchone()
            if row is None:
                raise NotFoundError(f"Project '{project_id}' not found.", code="project_not_found")
            return self._hydrate_projects(conn, [row])[0]

    def create_project(self, payload: ProjectCreateRequest) -> dict[str, Any]:
        start_utc = _norm_utc(payload.start_date_utc)
        end_utc = _norm_utc(payload.end_date_utc)
        if start_utc and end_utc and parse_utc_iso(end_utc) < parse_utc_iso(start_utc):
            raise ValidationError("Project end_date must not precede start_date.")

        proj_id = new_id()
        now_iso = utc_now_iso()
        completed_at = now_iso if payload.status == "completed" else None
        initial_progress = 100.0 if payload.status == "completed" else payload.progress

        with self.db.transaction() as conn:
            ensure_foreign_refs_exist(conn, category_id=payload.category_id, goal_id=payload.goal_id)
            conn.execute(
                """
                INSERT INTO projects (
                    id, name, description, category_id, goal_id, mode,
                    start_date_utc, end_date_utc, status, priority, progress,
                    created_at, updated_at, completed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    proj_id,
                    payload.name,
                    payload.description.strip(),
                    payload.category_id,
                    payload.goal_id,
                    payload.mode,
                    start_utc,
                    end_utc,
                    payload.status,
                    payload.priority,
                    initial_progress,
                    now_iso,
                    now_iso,
                    completed_at,
                ),
            )
            for idx, m in enumerate(payload.milestones, start=1):
                conn.execute(
                    """
                    INSERT INTO project_milestones (
                        id, project_id, title, description, due_date_utc, is_completed,
                        sort_order, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?);
                    """,
                    (
                        new_id(),
                        proj_id,
                        m.title.strip(),
                        m.description.strip(),
                        _norm_utc(m.due_date_utc),
                        m.sort_order or idx,
                        now_iso,
                        now_iso,
                    ),
                )
            recalculate_project_progress_in_tx(conn, proj_id, now_iso)
            row = conn.execute("SELECT * FROM projects WHERE id = ?;", (proj_id,)).fetchone()
            return self._hydrate_projects(conn, [row])[0]

    def update_project(self, project_id: str, payload: ProjectUpdateRequest) -> dict[str, Any]:
        patch = payload.model_dump(exclude_unset=True)
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            existing = conn.execute("SELECT * FROM projects WHERE id = ?;", (project_id,)).fetchone()
            if existing is None:
                raise NotFoundError(f"Project '{project_id}' not found.", code="project_not_found")
            merged = dict(existing)

            for f in ("start_date_utc", "end_date_utc"):
                if f in patch:
                    patch[f] = _norm_utc(patch[f])
            if "name" in patch and patch["name"] is not None:
                patch["name"] = patch["name"].strip()
                if not patch["name"]:
                    raise ValidationError("Project name cannot be empty.")
            if "description" in patch and patch["description"] is not None:
                patch["description"] = patch["description"].strip()

            merged.update(patch)
            if merged["start_date_utc"] and merged["end_date_utc"]:
                if parse_utc_iso(merged["end_date_utc"]) < parse_utc_iso(merged["start_date_utc"]):
                    raise ValidationError("Project end_date must not precede start_date.")

            ensure_foreign_refs_exist(
                conn,
                category_id=patch.get("category_id"),
                goal_id=patch.get("goal_id"),
            )

            if merged["status"] == "completed" and existing["status"] != "completed":
                merged["completed_at"] = now_iso
                merged["progress"] = 100.0
            elif merged["status"] != "completed":
                merged["completed_at"] = None

            conn.execute(
                """
                UPDATE projects SET
                    name = ?, description = ?, category_id = ?, goal_id = ?, mode = ?,
                    start_date_utc = ?, end_date_utc = ?, status = ?, priority = ?,
                    progress = ?, updated_at = ?, completed_at = ?
                WHERE id = ?;
                """,
                (
                    merged["name"],
                    merged["description"],
                    merged["category_id"],
                    merged["goal_id"],
                    merged["mode"],
                    merged["start_date_utc"],
                    merged["end_date_utc"],
                    merged["status"],
                    merged["priority"],
                    merged["progress"],
                    now_iso,
                    merged["completed_at"],
                    project_id,
                ),
            )
            if "progress" not in patch:
                recalculate_project_progress_in_tx(conn, project_id, now_iso)
            row = conn.execute("SELECT * FROM projects WHERE id = ?;", (project_id,)).fetchone()
            return self._hydrate_projects(conn, [row])[0]

    def delete_project(self, project_id: str) -> None:
        with self.db.transaction() as conn:
            found = conn.execute("SELECT id FROM projects WHERE id = ?;", (project_id,)).fetchone()
            if found is None:
                raise NotFoundError(f"Project '{project_id}' not found.", code="project_not_found")
            conn.execute("DELETE FROM projects WHERE id = ?;", (project_id,))
