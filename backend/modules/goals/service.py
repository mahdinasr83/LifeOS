"""Service layer for Goals and unified Milestones (/api/goals, /api/milestones)."""

from __future__ import annotations

from typing import Any

from backend.core.database import DatabaseManager, new_id, utc_now_iso
from backend.core.exceptions import ConflictError, NotFoundError, ValidationError
from backend.core.progress import (
    compute_goal_progress_breakdown,
    recalculate_goal_progress_in_tx,
    recalculate_project_progress_in_tx,
)
from backend.core.timezone import format_utc_iso, parse_utc_iso
from backend.modules.goals.schemas import (
    GoalCreateRequest,
    GoalUpdateRequest,
    MilestoneCreateRequest,
    MilestoneUpdateRequest,
)
from backend.modules.tasks.repository import ensure_foreign_refs_exist


def _norm_utc(value: str | None) -> str | None:
    if not value:
        return None
    return format_utc_iso(parse_utc_iso(value))


def _has_goal_cycle(conn, goal_id: str, candidate_parent_id: str | None) -> bool:
    cur = candidate_parent_id
    visited = {goal_id}
    while cur is not None:
        if cur in visited:
            return True
        visited.add(cur)
        row = conn.execute("SELECT parent_goal_id FROM goals WHERE id = ?;", (cur,)).fetchone()
        cur = row["parent_goal_id"] if row else None
    return False


def _format_goal_milestone(row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "goal_id": row["goal_id"],
        "project_id": None,
        "kind": "goal",
        "title": row["title"],
        "description": row["description"],
        "due_date_utc": row["due_date_utc"],
        "is_completed": bool(row["is_completed"]),
        "weight": float(row["weight"]),
        "sort_order": row["sort_order"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "completed_at": row["completed_at"],
    }


def _format_project_milestone(row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "goal_id": None,
        "project_id": row["project_id"],
        "kind": "project",
        "title": row["title"],
        "description": row["description"],
        "due_date_utc": row["due_date_utc"],
        "is_completed": bool(row["is_completed"]),
        "weight": 1.0,
        "sort_order": row["sort_order"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "completed_at": row["completed_at"],
    }


class GoalService:
    """Manages multi-horizon goals, sub-goals, milestones, and hybrid progress."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def _hydrate_goals(self, conn, rows: list) -> list[dict[str, Any]]:
        if not rows:
            return []
        goal_ids = [r["id"] for r in rows]
        ph = ",".join("?" for _ in goal_ids)

        cat_map = {r["id"]: dict(r) for r in conn.execute("SELECT id, name, color FROM categories;").fetchall()}

        ms_by_goal: dict[str, list[dict[str, Any]]] = {gid: [] for gid in goal_ids}
        for m in conn.execute(
            f"SELECT * FROM goal_milestones WHERE goal_id IN ({ph}) ORDER BY sort_order ASC, created_at ASC;",
            goal_ids,
        ).fetchall():
            ms_by_goal[m["goal_id"]].append(_format_goal_milestone(m))

        tasks_by_goal: dict[str, list[dict[str, Any]]] = {gid: [] for gid in goal_ids}
        for t in conn.execute(
            f"SELECT id, title, status, priority, goal_id, deadline_utc FROM tasks WHERE goal_id IN ({ph}) AND is_archived = 0;",
            goal_ids,
        ).fetchall():
            tasks_by_goal[t["goal_id"]].append(dict(t))

        projs_by_goal: dict[str, list[dict[str, Any]]] = {gid: [] for gid in goal_ids}
        for p in conn.execute(
            f"SELECT id, name, status, progress, goal_id FROM projects WHERE goal_id IN ({ph});",
            goal_ids,
        ).fetchall():
            projs_by_goal[p["goal_id"]].append(dict(p))

        subgoals_by_parent: dict[str, list[dict[str, Any]]] = {gid: [] for gid in goal_ids}
        for sg in conn.execute(
            f"SELECT id, title, horizon, status, computed_progress, parent_goal_id FROM goals WHERE parent_goal_id IN ({ph});",
            goal_ids,
        ).fetchall():
            subgoals_by_parent[sg["parent_goal_id"]].append(dict(sg))

        results: list[dict[str, Any]] = []
        for r in rows:
            gid = r["id"]
            cat = cat_map.get(r["category_id"]) if r["category_id"] else None
            ms = ms_by_goal[gid]
            linked_tasks = tasks_by_goal[gid]
            t_done = sum(1 for t in linked_tasks if t["status"] == "completed")
            m_done = sum(1 for m in ms if m["is_completed"])
            m_total_w = sum(m["weight"] for m in ms)
            m_done_w = sum(m["weight"] for m in ms if m["is_completed"])

            breakdown = compute_goal_progress_breakdown(
                manual_progress=float(r["manual_progress"]),
                weight_manual=float(r["weight_manual"]),
                weight_tasks=float(r["weight_tasks"]),
                weight_milestones=float(r["weight_milestones"]),
                tasks_completed=t_done,
                tasks_total=len(linked_tasks),
                milestone_completed_weight=m_done_w,
                milestone_total_weight=m_total_w,
                milestones_completed=m_done,
                milestones_total=len(ms),
            )
            if r["status"] == "completed":
                breakdown["computed_progress"] = 100.0

            results.append(
                {
                    "id": gid,
                    "title": r["title"],
                    "description": r["description"],
                    "horizon": r["horizon"],
                    "category_id": r["category_id"],
                    "category_name": cat["name"] if cat else None,
                    "category_color": cat["color"] if cat else None,
                    "parent_goal_id": r["parent_goal_id"],
                    "start_date_utc": r["start_date_utc"],
                    "deadline_utc": r["deadline_utc"],
                    "status": r["status"],
                    "manual_progress": float(r["manual_progress"]),
                    "computed_progress": float(r["computed_progress"]),
                    "weight_manual": float(r["weight_manual"]),
                    "weight_tasks": float(r["weight_tasks"]),
                    "weight_milestones": float(r["weight_milestones"]),
                    "importance_weight": int(r["importance_weight"]),
                    "progress_breakdown": breakdown,
                    "milestones": ms,
                    "sub_goals": subgoals_by_parent[gid],
                    "linked_tasks": linked_tasks,
                    "linked_projects": projs_by_goal[gid],
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                    "completed_at": r["completed_at"],
                }
            )
        return results

    def list_goals(
        self,
        *,
        horizon: str | None = None,
        status: str | None = None,
        category_id: str | None = None,
        parent_goal_id: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if horizon:
            clauses.append("horizon = ?")
            params.append(horizon)
        if status:
            clauses.append("status = ?")
            params.append(status)
        if category_id:
            clauses.append("category_id = ?")
            params.append(category_id)
        if parent_goal_id:
            clauses.append("parent_goal_id = ?")
            params.append(parent_goal_id)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.db.connection() as conn:
            rows = conn.execute(
                f"SELECT * FROM goals {where_sql} ORDER BY importance_weight DESC, created_at DESC;",
                params,
            ).fetchall()
            return self._hydrate_goals(conn, rows)

    def get_goal(self, goal_id: str) -> dict[str, Any]:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM goals WHERE id = ?;", (goal_id,)).fetchone()
            if row is None:
                raise NotFoundError(f"Goal '{goal_id}' not found.", code="goal_not_found")
            return self._hydrate_goals(conn, [row])[0]

    def create_goal(self, payload: GoalCreateRequest) -> dict[str, Any]:
        start_utc = _norm_utc(payload.start_date_utc)
        deadline_utc = _norm_utc(payload.deadline_utc)
        if start_utc and deadline_utc and parse_utc_iso(deadline_utc) < parse_utc_iso(start_utc):
            raise ValidationError("Goal deadline must not precede start_date.")

        goal_id = new_id()
        now_iso = utc_now_iso()
        completed_at = now_iso if payload.status == "completed" else None

        with self.db.transaction() as conn:
            ensure_foreign_refs_exist(conn, category_id=payload.category_id, goal_id=payload.parent_goal_id)
            conn.execute(
                """
                INSERT INTO goals (
                    id, title, description, horizon, category_id, parent_goal_id,
                    start_date_utc, deadline_utc, status, manual_progress, computed_progress,
                    weight_manual, weight_tasks, weight_milestones, importance_weight,
                    created_at, updated_at, completed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    goal_id,
                    payload.title,
                    payload.description.strip(),
                    payload.horizon,
                    payload.category_id,
                    payload.parent_goal_id,
                    start_utc,
                    deadline_utc,
                    payload.status,
                    payload.manual_progress,
                    payload.manual_progress,
                    payload.weight_manual,
                    payload.weight_tasks,
                    payload.weight_milestones,
                    payload.importance_weight,
                    now_iso,
                    now_iso,
                    completed_at,
                ),
            )
            for idx, m in enumerate(payload.milestones, start=1):
                conn.execute(
                    """
                    INSERT INTO goal_milestones (
                        id, goal_id, title, description, due_date_utc, is_completed,
                        weight, sort_order, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?, ?);
                    """,
                    (
                        new_id(),
                        goal_id,
                        m.title.strip(),
                        m.description.strip(),
                        _norm_utc(m.due_date_utc),
                        m.weight,
                        m.sort_order or idx,
                        now_iso,
                        now_iso,
                    ),
                )
            recalculate_goal_progress_in_tx(conn, goal_id, now_iso)
            row = conn.execute("SELECT * FROM goals WHERE id = ?;", (goal_id,)).fetchone()
            return self._hydrate_goals(conn, [row])[0]

    def update_goal(self, goal_id: str, payload: GoalUpdateRequest) -> dict[str, Any]:
        patch = payload.model_dump(exclude_unset=True)
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            existing = conn.execute("SELECT * FROM goals WHERE id = ?;", (goal_id,)).fetchone()
            if existing is None:
                raise NotFoundError(f"Goal '{goal_id}' not found.", code="goal_not_found")
            merged = dict(existing)

            for f in ("start_date_utc", "deadline_utc"):
                if f in patch:
                    patch[f] = _norm_utc(patch[f])
            if "title" in patch and patch["title"] is not None:
                patch["title"] = patch["title"].strip()
                if not patch["title"]:
                    raise ValidationError("Goal title cannot be empty.")
            if "description" in patch and patch["description"] is not None:
                patch["description"] = patch["description"].strip()

            merged.update(patch)
            if merged["start_date_utc"] and merged["deadline_utc"]:
                if parse_utc_iso(merged["deadline_utc"]) < parse_utc_iso(merged["start_date_utc"]):
                    raise ValidationError("Goal deadline must not precede start_date.")

            ensure_foreign_refs_exist(
                conn,
                category_id=patch.get("category_id"),
                goal_id=patch.get("parent_goal_id"),
            )
            if "parent_goal_id" in patch and _has_goal_cycle(conn, goal_id, patch["parent_goal_id"]):
                raise ConflictError("Parent goal creates a cycle.", code="goal_cycle")

            if merged["status"] == "completed" and existing["status"] != "completed":
                merged["completed_at"] = now_iso
            elif merged["status"] != "completed":
                merged["completed_at"] = None

            conn.execute(
                """
                UPDATE goals SET
                    title = ?, description = ?, horizon = ?, category_id = ?, parent_goal_id = ?,
                    start_date_utc = ?, deadline_utc = ?, status = ?, manual_progress = ?,
                    weight_manual = ?, weight_tasks = ?, weight_milestones = ?,
                    importance_weight = ?, updated_at = ?, completed_at = ?
                WHERE id = ?;
                """,
                (
                    merged["title"],
                    merged["description"],
                    merged["horizon"],
                    merged["category_id"],
                    merged["parent_goal_id"],
                    merged["start_date_utc"],
                    merged["deadline_utc"],
                    merged["status"],
                    merged["manual_progress"],
                    merged["weight_manual"],
                    merged["weight_tasks"],
                    merged["weight_milestones"],
                    merged["importance_weight"],
                    now_iso,
                    merged["completed_at"],
                    goal_id,
                ),
            )
            recalculate_goal_progress_in_tx(conn, goal_id, now_iso)
            row = conn.execute("SELECT * FROM goals WHERE id = ?;", (goal_id,)).fetchone()
            return self._hydrate_goals(conn, [row])[0]

    def delete_goal(self, goal_id: str) -> None:
        with self.db.transaction() as conn:
            found = conn.execute("SELECT id FROM goals WHERE id = ?;", (goal_id,)).fetchone()
            if found is None:
                raise NotFoundError(f"Goal '{goal_id}' not found.", code="goal_not_found")
            conn.execute("DELETE FROM goals WHERE id = ?;", (goal_id,))

    def recalculate_goal(self, goal_id: str) -> dict[str, Any]:
        with self.db.transaction() as conn:
            found = conn.execute("SELECT id FROM goals WHERE id = ?;", (goal_id,)).fetchone()
            if found is None:
                raise NotFoundError(f"Goal '{goal_id}' not found.", code="goal_not_found")
            recalculate_goal_progress_in_tx(conn, goal_id, utc_now_iso())
            row = conn.execute("SELECT * FROM goals WHERE id = ?;", (goal_id,)).fetchone()
            return self._hydrate_goals(conn, [row])[0]

    # --- Unified Milestones (/api/milestones) ---
    def list_milestones(
        self,
        *,
        goal_id: str | None = None,
        project_id: str | None = None,
    ) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            items: list[dict[str, Any]] = []
            if goal_id or not project_id:
                if goal_id:
                    rows = conn.execute(
                        "SELECT * FROM goal_milestones WHERE goal_id = ? ORDER BY sort_order ASC, created_at ASC;",
                        (goal_id,),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT * FROM goal_milestones ORDER BY sort_order ASC, created_at ASC;"
                    ).fetchall()
                items.extend(_format_goal_milestone(r) for r in rows)

            if project_id or not goal_id:
                if project_id:
                    rows = conn.execute(
                        "SELECT * FROM project_milestones WHERE project_id = ? ORDER BY sort_order ASC, created_at ASC;",
                        (project_id,),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT * FROM project_milestones ORDER BY sort_order ASC, created_at ASC;"
                    ).fetchall()
                items.extend(_format_project_milestone(r) for r in rows)
            return items

    def create_milestone(self, payload: MilestoneCreateRequest) -> dict[str, Any]:
        if bool(payload.goal_id) == bool(payload.project_id):
            raise ValidationError("Provide exactly one of 'goal_id' or 'project_id'.")

        ms_id = new_id()
        now_iso = utc_now_iso()
        due_utc = _norm_utc(payload.due_date_utc)

        with self.db.transaction() as conn:
            if payload.goal_id:
                ensure_foreign_refs_exist(conn, goal_id=payload.goal_id)
                conn.execute(
                    """
                    INSERT INTO goal_milestones (
                        id, goal_id, title, description, due_date_utc, is_completed,
                        weight, sort_order, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?, ?);
                    """,
                    (
                        ms_id,
                        payload.goal_id,
                        payload.title.strip(),
                        payload.description.strip(),
                        due_utc,
                        payload.weight,
                        payload.sort_order,
                        now_iso,
                        now_iso,
                    ),
                )
                recalculate_goal_progress_in_tx(conn, payload.goal_id, now_iso)
                row = conn.execute("SELECT * FROM goal_milestones WHERE id = ?;", (ms_id,)).fetchone()
                return _format_goal_milestone(row)

            assert payload.project_id is not None
            ensure_foreign_refs_exist(conn, project_id=payload.project_id)
            conn.execute(
                """
                INSERT INTO project_milestones (
                    id, project_id, title, description, due_date_utc, is_completed,
                    sort_order, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?);
                """,
                (
                    ms_id,
                    payload.project_id,
                    payload.title.strip(),
                    payload.description.strip(),
                    due_utc,
                    payload.sort_order,
                    now_iso,
                    now_iso,
                ),
            )
            recalculate_project_progress_in_tx(conn, payload.project_id, now_iso)
            row = conn.execute("SELECT * FROM project_milestones WHERE id = ?;", (ms_id,)).fetchone()
            return _format_project_milestone(row)

    def update_milestone(self, milestone_id: str, payload: MilestoneUpdateRequest) -> dict[str, Any]:
        patch = payload.model_dump(exclude_unset=True)
        now_iso = utc_now_iso()

        with self.db.transaction() as conn:
            g_row = conn.execute("SELECT * FROM goal_milestones WHERE id = ?;", (milestone_id,)).fetchone()
            if g_row is not None:
                merged = dict(g_row)
                if "due_date_utc" in patch:
                    patch["due_date_utc"] = _norm_utc(patch["due_date_utc"])
                if "is_completed" in patch and patch["is_completed"] is not None:
                    patch["is_completed"] = 1 if patch["is_completed"] else 0
                merged.update(patch)
                completed_at = (
                    now_iso
                    if merged["is_completed"] and not g_row["is_completed"]
                    else (None if not merged["is_completed"] else g_row["completed_at"])
                )
                conn.execute(
                    """
                    UPDATE goal_milestones
                    SET title = ?, description = ?, due_date_utc = ?, is_completed = ?,
                        weight = ?, sort_order = ?, updated_at = ?, completed_at = ?
                    WHERE id = ?;
                    """,
                    (
                        merged["title"].strip(),
                        merged["description"].strip(),
                        merged["due_date_utc"],
                        merged["is_completed"],
                        merged["weight"],
                        merged["sort_order"],
                        now_iso,
                        completed_at,
                        milestone_id,
                    ),
                )
                recalculate_goal_progress_in_tx(conn, g_row["goal_id"], now_iso)
                updated = conn.execute("SELECT * FROM goal_milestones WHERE id = ?;", (milestone_id,)).fetchone()
                return _format_goal_milestone(updated)

            p_row = conn.execute("SELECT * FROM project_milestones WHERE id = ?;", (milestone_id,)).fetchone()
            if p_row is not None:
                merged = dict(p_row)
                if "due_date_utc" in patch:
                    patch["due_date_utc"] = _norm_utc(patch["due_date_utc"])
                if "is_completed" in patch and patch["is_completed"] is not None:
                    patch["is_completed"] = 1 if patch["is_completed"] else 0
                merged.update(patch)
                completed_at = (
                    now_iso
                    if merged["is_completed"] and not p_row["is_completed"]
                    else (None if not merged["is_completed"] else p_row["completed_at"])
                )
                conn.execute(
                    """
                    UPDATE project_milestones
                    SET title = ?, description = ?, due_date_utc = ?, is_completed = ?,
                        sort_order = ?, updated_at = ?, completed_at = ?
                    WHERE id = ?;
                    """,
                    (
                        merged["title"].strip(),
                        merged["description"].strip(),
                        merged["due_date_utc"],
                        merged["is_completed"],
                        merged["sort_order"],
                        now_iso,
                        completed_at,
                        milestone_id,
                    ),
                )
                recalculate_project_progress_in_tx(conn, p_row["project_id"], now_iso)
                updated = conn.execute("SELECT * FROM project_milestones WHERE id = ?;", (milestone_id,)).fetchone()
                return _format_project_milestone(updated)

            raise NotFoundError(f"Milestone '{milestone_id}' not found.", code="milestone_not_found")

    def delete_milestone(self, milestone_id: str) -> None:
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            g_row = conn.execute("SELECT goal_id FROM goal_milestones WHERE id = ?;", (milestone_id,)).fetchone()
            if g_row is not None:
                conn.execute("DELETE FROM goal_milestones WHERE id = ?;", (milestone_id,))
                recalculate_goal_progress_in_tx(conn, g_row["goal_id"], now_iso)
                return

            p_row = conn.execute("SELECT project_id FROM project_milestones WHERE id = ?;", (milestone_id,)).fetchone()
            if p_row is not None:
                conn.execute("DELETE FROM project_milestones WHERE id = ?;", (milestone_id,))
                recalculate_project_progress_in_tx(conn, p_row["project_id"], now_iso)
                return

            raise NotFoundError(f"Milestone '{milestone_id}' not found.", code="milestone_not_found")
