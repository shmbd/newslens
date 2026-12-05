"""Pyodide-safe LLM invocation helpers for Cloudflare Workers AI and optional Gemini API."""

from __future__ import annotations

import json
import re
from typing import Any

DEFAULT_PRIMARY_MODEL = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
DEFAULT_FALLBACK_MODEL = "@cf/meta/llama-3.1-8b-instruct"


def _env_str(env: Any, key: str, default: str = "") -> str:
    if env is None:
        return default
    val = env.get(key, default) if isinstance(env, dict) else getattr(env, key, default)
    return default if val is None else str(val)


def _to_native_js_object(payload: dict[str, Any]) -> Any:
    """Convert Python dict to a pure JS object with zero borrowed PyProxies."""
    try:
        import js  # type: ignore

        return js.JSON.parse(json.dumps(payload, ensure_ascii=False))
    except ImportError:
        return payload


def extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Safely extract a JSON object from an LLM response that may include markdown fences."""
    if not raw_text:
        return None
    text = raw_text.strip()
    # Strip ```json ... ``` fences if present
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        text = fenced.group(1).strip()

    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        pass

    # Fallback: find outermost { ... }
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None
    return None


def _extract_response_text(raw_result: Any) -> str:
    if raw_result is None:
        return ""
    if hasattr(raw_result, "to_py"):
        raw_result = raw_result.to_py()
    if isinstance(raw_result, str):
        return raw_result.strip()
    if isinstance(raw_result, dict):
        if isinstance(raw_result.get("response"), str):
            return raw_result["response"].strip()
        if isinstance(raw_result.get("response"), dict):
            return json.dumps(raw_result["response"], ensure_ascii=False)
        choices = raw_result.get("choices")
        if isinstance(choices, list) and choices:
            first = choices[0]
            if isinstance(first, dict):
                msg = first.get("message") or {}
                if isinstance(msg, dict) and isinstance(msg.get("content"), str):
                    return msg["content"].strip()
    return ""


async def call_llm_json(
    env: Any,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int = 900,
    temperature: float = 0.2,
    model_override: str | None = None,
) -> tuple[dict[str, Any] | None, str]:
    """Call Workers AI (primary -> fallback) and parse a JSON object response.

    Returns (parsed_json_or_none, model_used_name).
    """
    ai_binding = None
    if env is not None:
        ai_binding = env.get("AI") if isinstance(env, dict) else getattr(env, "AI", None)
    if ai_binding is None:
        return None, ""

    primary = model_override or _env_str(env, "AI_MODEL", DEFAULT_PRIMARY_MODEL).strip() or DEFAULT_PRIMARY_MODEL
    fallback = _env_str(env, "AI_FALLBACK_MODEL", DEFAULT_FALLBACK_MODEL).strip() or DEFAULT_FALLBACK_MODEL
    models = [primary] if primary == fallback else [primary, fallback]

    payload: dict[str, Any] = {
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": max_tokens,
        "temperature": temperature,
    }

    for model in models:
        try:
            js_payload = _to_native_js_object(payload)
            raw_result = await ai_binding.run(model, js_payload)
            text = _extract_response_text(raw_result)
            parsed = extract_json_object(text)
            if parsed is not None:
                return parsed, model
        except Exception:
            continue

    return None, ""
