"""Integration tests for Goals, Milestones, Projects, and automatic task progress synchronization."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _auth_headers(client: TestClient) -> dict[str, str]:
    res = client.post(
        "/api/auth/setup",
        json={"username": "admin", "password": "LifeOS#Password1"},
    )
    assert res.status_code == 201
    return {"X-CSRF-Token": res.json()["csrf_token"]}


def test_goals_subgoals_cycle_protection_and_weighted_progress_sync(client: TestClient) -> None:
    headers = _auth_headers(client)

    parent_goal = client.post(
        "/api/goals",
        json={
            "title": "Master Distributed Systems",
            "horizon": "long_term",
            "category_id": "cat_study",
            "importance_weight": 5,
            "manual_progress": 50.0,
            "weight_manual": 0.2,
            "weight_tasks": 0.4,
            "weight_milestones": 0.4,
            "milestones": [
                {"title": "Read Raft paper", "weight": 1.0},
                {"title": "Build Raft prototype", "weight": 3.0},
            ],
        },
        headers=headers,
    )
    assert parent_goal.status_code == 201
    gid = parent_goal.json()["id"]
    assert parent_goal.json()["computed_progress"] == 16.67  # (0.2*50 + 0.4*0)/0.6

    # Sub-goal linking & cycle protection
    sub_goal = client.post(
        "/api/goals",
        json={"title": "Implement Log Replication", "horizon": "short_term", "parent_goal_id": gid},
        headers=headers,
    ).json()
    cycle_attempt = client.patch(
        f"/api/goals/{gid}",
        json={"parent_goal_id": sub_goal["id"]},
        headers=headers,
    )
    assert cycle_attempt.status_code == 409
    assert cycle_attempt.json()["error"]["code"] == "goal_cycle"

    # Link 2 tasks to parent_goal
    t1 = client.post("/api/tasks", json={"title": "Task 1", "goal_id": gid}, headers=headers).json()
    t2 = client.post("/api/tasks", json={"title": "Task 2", "goal_id": gid}, headers=headers).json()

    # Complete heavy milestone (weight 3/4 = 75%) and 1 of 2 tasks (50%)
    ms_heavy_id = parent_goal.json()["milestones"][1]["id"]
    client.patch(f"/api/milestones/{ms_heavy_id}", json={"is_completed": True}, headers=headers)
    client.patch(f"/api/tasks/{t1['id']}", json={"status": "completed"}, headers=headers)

    refreshed = client.get(f"/api/goals/{gid}").json()
    # (0.2*50 + 0.4*50 + 0.4*75) = 60.0
    assert refreshed["computed_progress"] == 60.0
    assert refreshed["progress_breakdown"]["tasks_completed"] == 1
    assert refreshed["progress_breakdown"]["milestones_progress"] == 75.0

    # Delete remaining incomplete task t2 -> tasks become 1/1 = 100% -> 0.2*50 + 0.4*100 + 0.4*75 = 80.0
    client.delete(f"/api/tasks/{t2['id']}", headers=headers)
    after_delete = client.get(f"/api/goals/{gid}").json()
    assert after_delete["computed_progress"] == 80.0


def test_projects_simple_advanced_and_unified_milestones(client: TestClient) -> None:
    headers = _auth_headers(client)

    goal = client.post(
        "/api/goals",
        json={"title": "Launch LifeOS", "horizon": "mid_term"},
        headers=headers,
    ).json()

    simple_proj = client.post(
        "/api/projects",
        json={"name": "Clean Desk", "mode": "simple", "category_id": "cat_personal"},
        headers=headers,
    )
    assert simple_proj.status_code == 201
    sp_id = simple_proj.json()["id"]
    done_sp = client.patch(f"/api/projects/{sp_id}", json={"status": "completed"}, headers=headers).json()
    assert done_sp["progress"] == 100.0

    adv_proj = client.post(
        "/api/projects",
        json={
            "name": "LifeOS v1",
            "mode": "advanced",
            "category_id": "cat_projects",
            "goal_id": goal["id"],
            "priority": "high",
            "milestones": [{"title": "Backend API"}, {"title": "Frontend UI"}],
        },
        headers=headers,
    ).json()
    ap_id = adv_proj["id"]

    t1 = client.post("/api/tasks", json={"title": "API", "project_id": ap_id}, headers=headers).json()
    t2 = client.post("/api/tasks", json={"title": "UI", "project_id": ap_id}, headers=headers).json()

    # Complete 1/2 milestones (50%) and 1/2 tasks (50%) -> project progress 50%
    ms_id = adv_proj["milestones"][0]["id"]
    client.patch(f"/api/milestones/{ms_id}", json={"is_completed": True}, headers=headers)
    client.patch(f"/api/tasks/{t1['id']}", json={"status": "completed"}, headers=headers)
    p_mid = client.get(f"/api/projects/{ap_id}").json()
    assert p_mid["progress"] == 50.0

    # Complete task t2 -> tasks 100%, milestones 50% -> average 75%
    client.patch(f"/api/tasks/{t2['id']}", json={"status": "completed"}, headers=headers)
    p_after = client.get(f"/api/projects/{ap_id}").json()
    assert p_after["progress"] == 75.0

    # Unified /api/milestones validation
    bad_ms = client.post("/api/milestones", json={"title": "Orphan"}, headers=headers)
    assert bad_ms.status_code == 422
    assert len(client.get("/api/milestones", params={"project_id": ap_id}).json()) == 2
