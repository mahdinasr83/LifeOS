"""Unit tests for multi-provider LLM adapters, base URL security, and FA/EN NL parsing."""

from __future__ import annotations

import json

import httpx
import pytest

from backend.core.exceptions import ValidationError
from backend.modules.ai.nl_parser import (
    parse_natural_language_locally,
    suggest_subtasks_offline,
)
from backend.modules.ai.providers import (
    estimate_cost_usd,
    invoke_llm_provider,
    validate_provider_base_url,
)


def test_persian_and_english_nl_parser() -> None:
    fa_ev = parse_natural_language_locally("فردا ساعت ۱۴:۳۰ جلسه مهم با تیم مهندسی ۶۰ دقیقه")
    assert fa_ev["entity_type"] == "event"
    assert fa_ev["category_id"] == "cat_work"
    assert fa_ev["start_at_utc"] is not None
    assert fa_ev["end_at_utc"] is not None

    en_task = parse_natural_language_locally("Urgent task review thesis chapter tomorrow at 09:00 for 45 min")
    assert en_task["entity_type"] == "task"
    assert en_task["priority"] == "urgent"
    assert en_task["category_id"] == "cat_study"
    assert en_task["estimated_minutes"] == 45
    assert en_task["deadline_utc"] is not None

    note = parse_natural_language_locally("یادداشت: ایده معماری ماژول جدید", target_hint="auto")
    assert note["entity_type"] == "note"


def test_subtask_breakdown_helper() -> None:
    steps = suggest_subtasks_offline("Thesis", "Write intro, Build benchmark, Verify charts", "en")
    assert steps == ["Write intro", "Build benchmark", "Verify charts"]

    fallback_fa = suggest_subtasks_offline("پروژه نهایی", "", "fa")
    assert len(fallback_fa) == 3


def test_provider_base_url_security() -> None:
    assert validate_provider_base_url("openai", None) == "https://api.openai.com/v1"
    assert validate_provider_base_url("ollama", "http://127.0.0.1:11434/") == "http://127.0.0.1:11434"
    with pytest.raises(ValidationError) as exc:
        validate_provider_base_url("custom", "http://remote-gateway.example/v1")
    assert exc.value.code == "insecure_ai_base_url"


def test_multi_provider_adapters_with_mock_transport() -> None:
    def make_factory(body: dict):
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json=body)

        transport = httpx.MockTransport(handler)
        return lambda: httpx.Client(transport=transport)

    openai_res = invoke_llm_provider(
        provider="openai",
        model="gpt-4o-mini",
        base_url="",
        api_key="test-token-openai",
        system_prompt="sys",
        user_prompt="usr",
        client_factory=make_factory(
            {
                "choices": [{"message": {"content": '{"summary": "OK from OpenAI"}'}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50},
            }
        ),
    )
    assert openai_res.status == "success"
    assert openai_res.structured_json == {"summary": "OK from OpenAI"}
    assert openai_res.estimated_cost_usd > 0

    anthropic_res = invoke_llm_provider(
        provider="anthropic",
        model="claude-3-5-haiku-latest",
        base_url="",
        api_key="test-token-anthropic",
        system_prompt="sys",
        user_prompt="usr",
        client_factory=make_factory(
            {
                "content": [{"type": "text", "text": "Hello Claude"}],
                "usage": {"input_tokens": 40, "output_tokens": 10},
            }
        ),
    )
    assert anthropic_res.status == "success"
    assert anthropic_res.reply_text == "Hello Claude"

    gemini_res = invoke_llm_provider(
        provider="gemini",
        model="gemini-2.0-flash",
        base_url="",
        api_key="test-token-gemini",
        system_prompt="sys",
        user_prompt="usr",
        client_factory=make_factory(
            {
                "candidates": [{"content": {"parts": [{"text": "Hello Gemini"}]}}],
                "usageMetadata": {"promptTokenCount": 30, "candidatesTokenCount": 12},
            }
        ),
    )
    assert gemini_res.status == "success"
    assert gemini_res.reply_text == "Hello Gemini"

    ollama_res = invoke_llm_provider(
        provider="ollama",
        model="llama3.1",
        base_url="",
        api_key=None,
        system_prompt="sys",
        user_prompt="usr",
        client_factory=make_factory(
            {
                "message": {"content": json.dumps({"summary": "Local Ollama OK"})},
                "prompt_eval_count": 20,
                "eval_count": 10,
            }
        ),
    )
    assert ollama_res.status == "success"
    assert ollama_res.estimated_cost_usd == 0.0
    assert estimate_cost_usd("ollama", "llama3.1", 1000, 1000) == 0.0


def test_network_outage_returns_offline_outcome() -> None:
    def failing_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("No internet")

    factory = lambda: httpx.Client(transport=httpx.MockTransport(failing_handler))
    res = invoke_llm_provider(
        provider="openai",
        model="gpt-4o-mini",
        base_url="",
        api_key="test-token-offline",
        system_prompt="sys",
        user_prompt="usr",
        client_factory=factory,
    )
    assert res.status == "offline"
