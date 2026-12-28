"""Integration tests for AI Assistant API, DPAPI key storage, privacy controls, offline fallback, and approvals."""

from __future__ import annotations

import json

import httpx
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.core.database import utc_now
from backend.core.timezone import format_utc_iso
from backend.main import create_app


def _setup_headers(client: TestClient) -> dict[str, str]:
    res = client.post(
        "/api/auth/setup",
        json={"username": "admin", "password": "LifeOS#Password1"},
    )
    assert res.status_code == 201
    return {"X-CSRF-Token": res.json()["csrf_token"]}


def test_dpapi_api_key_masking_and_never_in_settings(isolated_settings: Settings) -> None:
    app = create_app(isolated_settings)
    with TestClient(app) as client:
        headers = _setup_headers(client)

        r = client.put(
            "/api/ai/api-key",
            json={"api_key": "local-test-secret-key-9876"},
            headers=headers,
        )
        assert r.status_code == 200
        assert r.json()["has_api_key"] is True
        assert r.json()["api_key_masked"] == "loc...9876"
        assert "local-test-secret-key-9876" not in r.text

        # Ensure full settings endpoint NEVER leaks raw key
        all_settings = client.get("/api/settings")
        assert all_settings.status_code == 200
        assert "local-test-secret-key-9876" not in all_settings.text

        deleted = client.delete("/api/ai/api-key", headers=headers)
        assert deleted.status_code == 200
        assert deleted.json()["has_api_key"] is False


def test_privacy_category_filter_and_outbound_preview(client: TestClient) -> None:
    headers = _setup_headers(client)

    client.post(
        "/api/tasks",
        json={"title": "Confidential Client Contract", "category_id": "cat_work"},
        headers=headers,
    )
    client.post(
        "/api/tasks",
        json={"title": "Buy Milk", "category_id": "cat_personal"},
        headers=headers,
    )

    # Disallow cat_work from AI context
    prof = client.put(
        "/api/ai/profile",
        json={
            "long_term_goals_summary": "Graduate with honors",
            "allowed_categories": ["cat_personal"],
        },
        headers=headers,
    )
    assert prof.status_code == 200
    assert prof.json()["allowed_categories"] == ["cat_personal"]

    preview = client.post(
        "/api/ai/preview",
        json={"action_type": "daily_plan", "user_message": "Plan my day"},
        headers=headers,
    )
    assert preview.status_code == 200
    body = preview.json()
    task_titles = [t["title"] for t in body["payload"]["active_tasks"]]
    assert "Buy Milk" in task_titles
    assert "Confidential Client Contract" not in task_titles


def test_offline_advisor_and_nl_confirmation_gate(client: TestClient) -> None:
    headers = _setup_headers(client)

    # NL parse when AI disabled -> offline parser produces confirmation-gated draft
    nl = client.post(
        "/api/ai/parse-nl",
        json={"text": "فردا ساعت ۱۵ تسک فوری ارسال گزارش", "target_hint": "task"},
        headers=headers,
    )
    assert nl.status_code == 200
    nl_body = nl.json()
    assert nl_body["used_offline_parser"] is True
    sug_id = nl_body["suggestion"]["id"]

    # Nothing created in /api/tasks before user confirmation!
    assert client.get("/api/tasks").json() == []

    # Reject a second suggestion -> does not create entity
    nl2 = client.post(
        "/api/ai/parse-nl",
        json={"text": "Ignore this draft", "target_hint": "task"},
        headers=headers,
    ).json()
    rej = client.post(f"/api/ai/suggestions/{nl2['suggestion']['id']}/reject", headers=headers)
    assert rej.status_code == 200
    assert rej.json()["status"] == "rejected"

    # Approve first suggestion with user edits -> task created with ai_approved history
    approved = client.post(
        f"/api/ai/suggestions/{sug_id}/approve",
        json={"edits": {"title": "ارسال گزارش تاییدشده"}},
        headers=headers,
    )
    assert approved.status_code == 200
    assert approved.json()["suggestion"]["status"] == "applied"
    created_task = approved.json()["applied_result"]
    assert created_task["title"] == "ارسال گزارش تاییدشده"

    history = client.get(f"/api/tasks/{created_task['id']}/history").json()
    assert any(h["change_source"] == "ai_approved" for h in history)

    # Task breakdown & daily plan work cleanly in offline mode
    bd = client.post(
        "/api/ai/chat",
        json={"action_type": "task_breakdown", "task_id": created_task["id"]},
        headers=headers,
    )
    assert bd.status_code == 200
    assert bd.json()["offline_fallback"] is True
    bd_sug_id = bd.json()["created_suggestions"][0]["id"]
    client.post(f"/api/ai/suggestions/{bd_sug_id}/approve", headers=headers)
    subs = client.get(f"/api/tasks/{created_task['id']}/subtasks").json()
    assert len(subs) == 3


def test_llm_structured_suggestions_inbox_triage_and_quota_limit(isolated_settings: Settings) -> None:
    app = create_app(isolated_settings)
    with TestClient(app) as client:
        headers = _setup_headers(client)

        inbox = client.post(
            "/api/inbox",
            json={"title": "Prepare server backup check", "item_type": "task"},
            headers=headers,
        ).json()

        # Mock external OpenAI response
        def fake_handler(_request: httpx.Request) -> httpx.Response:
            payload = {
                "summary": "Analyzed inbox and prepared 1 task suggestion.",
                "inbox_classifications": [{"inbox_id": inbox["id"], "category_id": "cat_work"}],
                "suggestions": [
                    {
                        "suggestion_type": "create_task",
                        "title": "Run Backup Audit",
                        "rationale": "Recommended from inbox analysis",
                        "payload": {
                            "title": "Run Backup Audit",
                            "category_id": "cat_work",
                            "priority": "high",
                            "estimated_minutes": 30,
                        },
                    }
                ],
            }
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": json.dumps(payload)}}],
                    "usage": {"prompt_tokens": 120, "completion_tokens": 80},
                },
            )

        app.state.ai_client_factory = lambda: httpx.Client(transport=httpx.MockTransport(fake_handler))

        client.put(
            "/api/ai/config",
            json={"enabled": True, "provider": "openai", "model": "gpt-4o-mini", "daily_request_limit": 1},
            headers=headers,
        )
        client.put("/api/ai/api-key", json={"api_key": "mock-openai-token-1234"}, headers=headers)

        chat_res = client.post(
            "/api/ai/chat",
            json={"action_type": "inbox_triage", "message": "Classify my inbox"},
            headers=headers,
        )
        assert chat_res.status_code == 200
        chat_body = chat_res.json()
        assert chat_body["offline_fallback"] is False
        assert len(chat_body["created_suggestions"]) == 1

        # Low-risk inbox suggestion saved automatically, while task creation remains gated!
        inbox_after = client.get("/api/inbox").json()[0]
        assert inbox_after["ai_suggested_category_id"] == "cat_work"
        assert client.get("/api/tasks").json() == []

        # Second call hits daily_request_limit = 1
        over_limit = client.post(
            "/api/ai/chat",
            json={"action_type": "chat", "message": "Second request"},
            headers=headers,
        )
        assert over_limit.status_code == 429
        assert over_limit.json()["error"]["code"] == "ai_quota_exceeded"

        hist = client.get("/api/ai/history").json()
        assert hist["summary"]["total_requests"] == 1
        assert hist["summary"]["daily_requests_used"] == 1
        assert hist["summary"]["total_input_tokens"] == 120

        test_conn = client.post("/api/ai/test", headers=headers)
        assert test_conn.status_code == 200
        assert test_conn.json()["ok"] is True


def test_network_disconnect_during_enabled_ai_falls_back_cleanly(isolated_settings: Settings) -> None:
    app = create_app(isolated_settings)
    with TestClient(app) as client:
        headers = _setup_headers(client)

        def drop_handler(_request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("Offline")

        app.state.ai_client_factory = lambda: httpx.Client(transport=httpx.MockTransport(drop_handler))
        client.put(
            "/api/ai/config",
            json={"enabled": True, "provider": "openai", "model": "gpt-4o-mini"},
            headers=headers,
        )
        client.put("/api/ai/api-key", json={"api_key": "mock-offline-token-5678"}, headers=headers)

        client.post(
            "/api/tasks",
            json={"title": "Unscheduled Task", "category_id": "cat_work", "estimated_minutes": 30},
            headers=headers,
        )

        res = client.post(
            "/api/ai/chat",
            json={"action_type": "weekly_plan", "message": "Plan this week"},
            headers=headers,
        )
        assert res.status_code == 200
        body = res.json()
        assert body["offline_fallback"] is True
        assert body["request"]["status"] == "offline"
        assert len(body["created_suggestions"]) == 1

        # Approving the schedule suggestion uses deterministic scheduler + marks block ai_approved
        sug_id = body["created_suggestions"][0]["id"]
        app_res = client.post(f"/api/ai/suggestions/{sug_id}/approve", headers=headers)
        assert app_res.status_code == 200
        blocks = client.get("/api/time-blocks").json()
        assert len(blocks) == 1
        assert blocks[0]["block_source"] == "ai_approved"
