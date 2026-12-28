"""Shared deterministic progress recalculation for Goals and Projects."""

from __future__ import annotations

from typing import Any


def compute_goal_progress_breakdown(
    *,
    manual_progress: float,
    weight_manual: float,
    weight_tasks: float,
    weight_milestones: float,
    tasks_completed: int,
    tasks_total: int,
    milestone_completed_weight: float,
    milestone_total_weight: float,
    milestones_completed: int,
    milestones_total: int,
) -> dict[str, Any]:
    """Combine manual %, task completion %, and weighted milestone completion %."""
    tasks_pct = (tasks_completed / tasks_total) * 100.0 if tasks_total > 0 else 0.0
    milestones_pct = (
        (milestone_completed_weight / milestone_total_weight) * 100.0
        if milestone_total_weight > 0
        else 0.0
    )

    active_pairs: list[tuple[float, float]] = []
    if weight_manual > 0:
        active_pairs.append((weight_manual, float(manual_progress)))
    if weight_tasks > 0 and tasks_total > 0:
        active_pairs.append((weight_tasks, tasks_pct))
    if weight_milestones > 0 and milestones_total > 0:
        active_pairs.append((weight_milestones, milestones_pct))

    total_w = sum(w for w, _ in active_pairs)
    if total_w > 0:
        computed = sum(w * val for w, val in active_pairs) / total_w
    else:
        computed = float(manual_progress) if weight_manual > 0 else 0.0

    computed = round(max(0.0, min(100.0, computed)), 2)
    return {
        "manual_progress": round(float(manual_progress), 2),
        "tasks_completed": tasks_completed,
        "tasks_total": tasks_total,
        "tasks_progress": round(tasks_pct, 2),
        "milestones_completed": milestones_completed,
        "milestones_total": milestones_total,
        "milestones_progress": round(milestones_pct, 2),
        "computed_progress": computed,
    }


def recalculate_goal_progress_in_tx(conn, goal_id: str | None, now_iso: str) -> dict[str, Any] | None:
    """Recompute and persist `goals.computed_progress` from tasks, milestones, and manual value."""
    if not goal_id:
        return None
    goal = conn.execute("SELECT * FROM goals WHERE id = ?;", (goal_id,)).fetchone()
    if goal is None:
        return None

    t_row = conn.execute(
        """
        SELECT
            COUNT(*) AS total_cnt,
            SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS done_cnt
        FROM tasks
        WHERE goal_id = ? AND is_archived = 0;
        """,
        (goal_id,),
    ).fetchone()
    tasks_total = int(t_row["total_cnt"] or 0)
    tasks_completed = int(t_row["done_cnt"] or 0)

    m_row = conn.execute(
        """
        SELECT
            COUNT(*) AS total_cnt,
            SUM(CASE WHEN is_completed = 1 THEN 1 ELSE 0 END) AS done_cnt,
            COALESCE(SUM(weight), 0.0) AS total_w,
            COALESCE(SUM(CASE WHEN is_completed = 1 THEN weight ELSE 0.0 END), 0.0) AS done_w
        FROM goal_milestones
        WHERE goal_id = ?;
        """,
        (goal_id,),
    ).fetchone()
    ms_total = int(m_row["total_cnt"] or 0)
    ms_completed = int(m_row["done_cnt"] or 0)

    breakdown = compute_goal_progress_breakdown(
        manual_progress=float(goal["manual_progress"]),
        weight_manual=float(goal["weight_manual"]),
        weight_tasks=float(goal["weight_tasks"]),
        weight_milestones=float(goal["weight_milestones"]),
        tasks_completed=tasks_completed,
        tasks_total=tasks_total,
        milestone_completed_weight=float(m_row["done_w"] or 0.0),
        milestone_total_weight=float(m_row["total_w"] or 0.0),
        milestones_completed=ms_completed,
        milestones_total=ms_total,
    )
    computed = 100.0 if goal["status"] == "completed" else breakdown["computed_progress"]
    breakdown["computed_progress"] = computed

    conn.execute(
        "UPDATE goals SET computed_progress = ?, updated_at = ? WHERE id = ?;",
        (computed, now_iso, goal_id),
    )
    return breakdown


def recalculate_project_progress_in_tx(conn, project_id: str | None, now_iso: str) -> float | None:
    """Recompute and persist `projects.progress` from linked tasks and project milestones."""
    if not project_id:
        return None
    proj = conn.execute("SELECT id, status, progress FROM projects WHERE id = ?;", (project_id,)).fetchone()
    if proj is None:
        return None

    if proj["status"] == "completed":
        conn.execute("UPDATE projects SET progress = 100.0, updated_at = ? WHERE id = ?;", (now_iso, project_id))
        return 100.0

    t_row = conn.execute(
        """
        SELECT COUNT(*) AS total_cnt,
               SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS done_cnt
        FROM tasks
        WHERE project_id = ? AND is_archived = 0;
        """,
        (project_id,),
    ).fetchone()
    m_row = conn.execute(
        """
        SELECT COUNT(*) AS total_cnt,
               SUM(CASE WHEN is_completed = 1 THEN 1 ELSE 0 END) AS done_cnt
        FROM project_milestones
        WHERE project_id = ?;
        """,
        (project_id,),
    ).fetchone()

    t_total = int(t_row["total_cnt"] or 0)
    t_done = int(t_row["done_cnt"] or 0)
    m_total = int(m_row["total_cnt"] or 0)
    m_done = int(m_row["done_cnt"] or 0)

    parts: list[float] = []
    if t_total > 0:
        parts.append((t_done / t_total) * 100.0)
    if m_total > 0:
        parts.append((m_done / m_total) * 100.0)

    if not parts:
        return float(proj["progress"])

    new_progress = round(sum(parts) / len(parts), 2)
    conn.execute(
        "UPDATE projects SET progress = ?, updated_at = ? WHERE id = ?;",
        (new_progress, now_iso, project_id),
    )
    return new_progress
