"""Splash local Metal/DFlash2 OpenAI-compatible provider (http://127.0.0.1:8000/v1)."""
from __future__ import annotations

import json
import time
from typing import Any, AsyncIterator

import httpx

from ..config import settings

SPLASH_PREFIX = "splash:"

_EFFORT_MAP = {
    "low": "low",
    "medium": "medium",
    "high": "high",
    "xhigh": "high",
    "extra high": "high",
    "deep": "high",
}


def is_splash_model(model: str | None) -> bool:
    if not model:
        return False
    m = model.strip()
    return m.startswith(SPLASH_PREFIX) or "Qwen4-35B-A3B" in m or "-Splash" in m


def strip_splash_prefix(model: str | None) -> str:
    if not model:
        return settings.splash_default_model
    m = model.strip()
    if m.startswith(SPLASH_PREFIX):
        return m[len(SPLASH_PREFIX):] or settings.splash_default_model
    return m


def _base_url() -> str:
    return settings.splash_base_url.rstrip("/")


async def list_models(timeout: float = 2.0) -> list[str]:
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.get(f"{_base_url()}/v1/models")
        r.raise_for_status()
        data = r.json()
        return [m["id"] for m in data.get("data", []) if m.get("id")]


async def health(timeout: float = 2.0) -> dict[str, Any]:
    try:
        models = await list_models(timeout=timeout)
        return {
            "status": "reachable",
            "connected": True,
            "base_url": _base_url(),
            "models": models or [settings.splash_default_model],
            "detail": "Splash Metal/DFlash2 API ready",
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "unreachable",
            "connected": False,
            "base_url": _base_url(),
            "models": [],
            "detail": str(exc),
        }


async def chat(
    model: str | None,
    messages: list[dict[str, Any]],
    *,
    thinking_level: str | None = None,
    max_tokens: int = 2048,
    temperature: float = 0.7,
) -> dict[str, Any]:
    model_id = strip_splash_prefix(model)
    payload: dict[str, Any] = {
        "model": model_id,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": False,
    }
    effort = _EFFORT_MAP.get((thinking_level or "").strip().lower())
    if effort:
        payload["reasoning_effort"] = effort
    t0 = time.perf_counter()
    async with httpx.AsyncClient(timeout=settings.ollama_timeout_s) as client:
        r = await client.post(f"{_base_url()}/v1/chat/completions", json=payload)
        r.raise_for_status()
        data = r.json()
    elapsed = max(time.perf_counter() - t0, 1e-6)
    choice = (data.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    text = msg.get("content") or ""
    usage = data.get("usage") or {}
    comp_tokens = int(usage.get("completion_tokens") or 0)
    return {
        "text": text,
        "model": data.get("model") or model_id,
        "usage": usage,
        "elapsed_s": round(elapsed, 3),
        "tokens_per_s": round(comp_tokens / elapsed, 2) if comp_tokens else None,
    }


async def stream_chat(
    model: str | None,
    messages: list[dict[str, Any]],
    *,
    thinking_level: str | None = None,
    max_tokens: int = 2048,
    temperature: float = 0.7,
) -> AsyncIterator[dict[str, Any]]:
    model_id = strip_splash_prefix(model)
    payload: dict[str, Any] = {
        "model": model_id,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": True,
    }
    effort = _EFFORT_MAP.get((thinking_level or "").strip().lower())
    if effort:
        payload["reasoning_effort"] = effort
    async with httpx.AsyncClient(timeout=settings.ollama_timeout_s) as client:
        async with client.stream("POST", f"{_base_url()}/v1/chat/completions", json=payload) as r:
            r.raise_for_status()
            async for line in r.aiter_lines():
                if not line or not line.startswith("data:"):
                    continue
                raw = line[5:].strip()
                if raw == "[DONE]":
                    break
                try:
                    chunk = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                delta = ((chunk.get("choices") or [{}])[0]).get("delta") or {}
                content = delta.get("content")
                if content:
                    yield {"text": content}
