"""Unit tests for Goal weighted hybrid progress calculation."""

from __future__ import annotations

from backend.core.progress import compute_goal_progress_breakdown


def test_weighted_goal_progress_with_all_components() -> None:
    # Manual=50 (w=0.2), Tasks=1/2=50% (w=0.4), Milestones weighted 3/(1+3)=75% (w=0.4)
    # Expected = (0.2*50 + 0.4*50 + 0.4*75) / 1.0 = 10 + 20 + 30 = 60.0
    res = compute_goal_progress_breakdown(
        manual_progress=50.0,
        weight_manual=0.2,
        weight_tasks=0.4,
        weight_milestones=0.4,
        tasks_completed=1,
        tasks_total=2,
        milestone_completed_weight=3.0,
        milestone_total_weight=4.0,
        milestones_completed=1,
        milestones_total=2,
    )
    assert res["tasks_progress"] == 50.0
    assert res["milestones_progress"] == 75.0
    assert res["computed_progress"] == 60.0


def test_goal_progress_normalizes_when_no_tasks_or_milestones_yet() -> None:
    # Only manual + milestones present (0 tasks): weights 0.2 and 0.4 normalize over 0.6
    # (0.2*100 + 0.4*100) / 0.6 = 100.0
    res = compute_goal_progress_breakdown(
        manual_progress=100.0,
        weight_manual=0.2,
        weight_tasks=0.4,
        weight_milestones=0.4,
        tasks_completed=0,
        tasks_total=0,
        milestone_completed_weight=2.0,
        milestone_total_weight=2.0,
        milestones_completed=2,
        milestones_total=2,
    )
    assert res["computed_progress"] == 100.0
