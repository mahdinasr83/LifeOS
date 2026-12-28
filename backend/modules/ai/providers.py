"""Provider-agnostic LLM HTTP adapters with offline resilience and cost estimation."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx

from backend.core.exceptions import ValidationError

DEFAULT_BASE_URLS: dict[str, str] = {
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
    "ollama": "http://127.0.0.1:11434",
}

DEFAULT_MODELS: dict[str, str] = {
    "openai": "gpt-4o-mini",
    "anthropic": "claude-3-5-haiku-latest",
    "gemini": "gemini-flash-lite-latest",
    "ollama": "llama3.1",
}

# Approximate per-1M token pricing in USD (input, output) for user budget tracking
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "claude-3-5-haiku": (0.80, 4.00),
    "claude-3-5-sonnet": (3.00, 15.00),
    "claude-3-7-sonnet": (3.00, 15.00),
    "gemini-flash-lite": (0.10, 0.40),
    "gemini-flash-latest": (0.15, 0.60),
    "gemini-3.1-flash-lite": (0.10, 0.40),
    "gemini-3.8-flash": (0.20, 0.80),
    "gemini-2.0-flash": (0.10, 0.40),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-pro": (1.25, 10.00),
}

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def validate_provider_base_url(provider: str, base_url: str | None) -> str:
    """Resolve and validate provider URL (HTTPS required for remote hosts; HTTP allowed for loopback)."""
    cleaned = (base_url or "").strip().rstrip("/")
    if not cleaned:
        cleaned = DEFAULT_BASE_URLS.get(provider, "")
    if provider == "none" or not cleaned:
        return ""

    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValidationError(
            "AI base URL must be a valid http(s) URL.",
            code="invalid_ai_base_url",
        )
    host = (parsed.hostname or "").lower()
    if parsed.scheme == "http" and host not in _LOOPBACK_HOSTS:
        raise ValidationError(
            "Non-localhost AI endpoints must use HTTPS to protect your API key.",
            code="insecure_ai_base_url",
        )
    return cleaned


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


def estimate_cost_usd(provider: str, model: str, input_tokens: int, output_tokens: int) -> float:
    if provider == "ollama" or provider == "none":
        return 0.0
    normalized = model.strip().lower()
    pricing = None
    for prefix, rates in MODEL_PRICING_PER_1M.items():
        if normalized.startswith(prefix):
            pricing = rates
            break
    if pricing is None:
        return 0.0
    in_rate, out_rate = pricing
    cost = (input_tokens / 1_000_000.0) * in_rate + (output_tokens / 1_000_000.0) * out_rate
    return round(cost, 6)


@dataclass(frozen=True)
class ProviderResult:
    status: str  # "success" | "offline" | "error"
    reply_text: str
    structured_json: dict[str, Any] | None
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float
    error_message: str = ""


def extract_json_block(text: str) -> dict[str, Any] | None:
    """Safely parse optional JSON object embedded in a model reply."""
    if not text:
        return None
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()
    try:
        parsed = json.loads(stripped)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    start = stripped.find("{")
    end = stripped.rfind("}")
    if 0 <= start < end:
        try:
            parsed = json.loads(stripped[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            return None
    return None


def invoke_llm_provider(
    *,
    provider: str,
    model: str,
    base_url: str,
    api_key: str | None,
    system_prompt: str,
    user_prompt: str,
    timeout_seconds: float = 25.0,
    client_factory: Any | None = None,
) -> ProviderResult:
    """Call configured LLM provider REST API without coupling business logic to one vendor."""
    if provider == "none":
        return ProviderResult(
            status="offline",
            reply_text="",
            structured_json=None,
            input_tokens=0,
            output_tokens=0,
            estimated_cost_usd=0.0,
            error_message="AI provider is not configured.",
        )

    if provider != "ollama" and not api_key:
        return ProviderResult(
            status="offline",
            reply_text="",
            structured_json=None,
            input_tokens=0,
            output_tokens=0,
            estimated_cost_usd=0.0,
            error_message="Missing API key in secure vault.",
        )

    resolved_url = validate_provider_base_url(provider, base_url)
    resolved_model = (model or DEFAULT_MODELS.get(provider, "")).strip()
    if not resolved_model:
        return ProviderResult(
            status="error",
            reply_text="",
            structured_json=None,
            input_tokens=0,
            output_tokens=0,
            estimated_cost_usd=0.0,
            error_message="AI model name is required.",
        )

    fallback_in_tokens = estimate_tokens(system_prompt) + estimate_tokens(user_prompt)

    try:
        http_cm = (
            client_factory()
            if client_factory is not None
            else httpx.Client(timeout=timeout_seconds)
        )
        with http_cm as client:
            if provider in {"openai", "custom"}:
                resp = client.post(
                    f"{resolved_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": resolved_model,
                        "temperature": 0.2,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                resp.raise_for_status()
                body = resp.json()
                text = (
                    body.get("choices", [{}])[0]
                    .get("message", {})
                    .get("content", "")
                )
                usage = body.get("usage") or {}
                in_tok = int(usage.get("prompt_tokens") or fallback_in_tokens)
                out_tok = int(usage.get("completion_tokens") or estimate_tokens(text))

            elif provider == "anthropic":
                resp = client.post(
                    f"{resolved_url}/messages",
                    headers={
                        "x-api-key": str(api_key),
                        "anthropic-version": "2023-06-01",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": resolved_model,
                        "max_tokens": 1200,
                        "system": system_prompt,
                        "messages": [{"role": "user", "content": user_prompt}],
                    },
                )
                resp.raise_for_status()
                body = resp.json()
                parts = body.get("content") or []
                text = "".join(
                    p.get("text", "") for p in parts if isinstance(p, dict)
                )
                usage = body.get("usage") or {}
                in_tok = int(usage.get("input_tokens") or fallback_in_tokens)
                out_tok = int(usage.get("output_tokens") or estimate_tokens(text))

            elif provider == "gemini":
                resp = client.post(
                    f"{resolved_url}/models/{resolved_model}:generateContent",
                    headers={
                        "x-goog-api-key": str(api_key),
                        "Content-Type": "application/json",
                    },
                    json={
                        "systemInstruction": {"parts": [{"text": system_prompt}]},
                        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                        "generationConfig": {"temperature": 0.2},
                    },
                )
                resp.raise_for_status()
                body = resp.json()
                candidates = body.get("candidates") or []
                parts = (
                    candidates[0].get("content", {}).get("parts", [])
                    if candidates
                    else []
                )
                text = "".join(
                    p.get("text", "")
                    for p in parts
                    if isinstance(p, dict) and not p.get("thought")
                )
                usage = body.get("usageMetadata") or {}
                in_tok = int(usage.get("promptTokenCount") or fallback_in_tokens)
                out_tok = int(usage.get("candidatesTokenCount") or estimate_tokens(text))

            elif provider == "ollama":
                resp = client.post(
                    f"{resolved_url}/api/chat",
                    headers={"Content-Type": "application/json"},
                    json={
                        "model": resolved_model,
                        "stream": False,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                resp.raise_for_status()
                body = resp.json()
                text = body.get("message", {}).get("content", "")
                in_tok = int(body.get("prompt_eval_count") or fallback_in_tokens)
                out_tok = int(body.get("eval_count") or estimate_tokens(text))

            else:
                return ProviderResult(
                    status="error",
                    reply_text="",
                    structured_json=None,
                    input_tokens=0,
                    output_tokens=0,
                    estimated_cost_usd=0.0,
                    error_message=f"Unsupported AI provider '{provider}'.",
                )

    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code if exc.response is not None else 0
        detail_msg = ""
        if exc.response is not None:
            try:
                err_json = exc.response.json()
                if isinstance(err_json, dict):
                    err_obj = err_json.get("error")
                    if isinstance(err_obj, dict) and err_obj.get("message"):
                        detail_msg = str(err_obj["message"])[:200]
            except Exception:
                detail_msg = ""
        msg = f"Provider HTTP {status_code}: {detail_msg}" if detail_msg else f"Provider HTTP error ({status_code})."
        return ProviderResult(
            status="error",
            reply_text="",
            structured_json=None,
            input_tokens=fallback_in_tokens,
            output_tokens=0,
            estimated_cost_usd=0.0,
            error_message=msg,
        )
    except (httpx.RequestError, OSError, ValueError) as exc:
        return ProviderResult(
            status="offline",
            reply_text="",
            structured_json=None,
            input_tokens=0,
            output_tokens=0,
            estimated_cost_usd=0.0,
            error_message=f"Provider unreachable or offline: {type(exc).__name__}.",
        )

    cleaned_text = str(text or "").strip()
    structured = extract_json_block(cleaned_text)
    cost = estimate_cost_usd(provider, resolved_model, in_tok, out_tok)
    return ProviderResult(
        status="success",
        reply_text=cleaned_text,
        structured_json=structured,
        input_tokens=in_tok,
        output_tokens=out_tok,
        estimated_cost_usd=cost,
    )
