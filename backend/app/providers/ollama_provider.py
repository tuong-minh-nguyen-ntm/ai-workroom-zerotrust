"""Ollama provider. Read/generate only: never pulls, deletes or moves models."""
import json
from typing import AsyncIterator

import httpx


class ProviderError(Exception):
    def __init__(self, message: str, status: int = 502, code: str = "PROVIDER_ERROR"):
        super().__init__(message)
        self.status, self.code = status, code


class OllamaProvider:
    name = "ollama"

    def __init__(self, base_url: str, keep_alive: str, timeout_s: float):
        self.base = base_url.rstrip("/")
        self.keep_alive = keep_alive
        self.client = httpx.AsyncClient(timeout=httpx.Timeout(timeout_s, connect=3.0))

    def capabilities(self) -> dict:
        return {"streaming": True, "cancellation": "close-connection", "list_models": True,
                "loaded_status": True, "load_unload": "planned-phase-2", "pull": False}

    async def health(self) -> dict:
        try:
            r = await self.client.get(f"{self.base}/api/version", timeout=2.5)
            r.raise_for_status()
            return {"status": "reachable", "version": r.json().get("version")}
        except Exception as e:  # noqa: BLE001
            return {"status": "unreachable", "detail": type(e).__name__}

    async def list_models(self) -> list[dict]:
        r = await self._get("/api/tags")
        return [{"name": m["name"], "size_bytes": m.get("size"), "digest": m.get("digest", "")[:12],
                 "family": m.get("details", {}).get("family"),
                 "parameter_size": m.get("details", {}).get("parameter_size"),
                 "quantization": m.get("details", {}).get("quantization_level")}
                for m in r.get("models", [])]

    async def loaded(self) -> list[dict]:
        r = await self._get("/api/ps")
        return [{"name": m["name"], "size_vram": m.get("size_vram"), "expires_at": m.get("expires_at"),
                 "context_length": m.get("context_length")} for m in r.get("models", [])]

    async def _get(self, path: str) -> dict:
        try:
            r = await self.client.get(f"{self.base}{path}", timeout=5)
        except httpx.HTTPError as e:
            raise ProviderError(f"Could not reach Ollama ({type(e).__name__})", 503, "PROVIDER_UNREACHABLE")
        if r.status_code != 200:
            raise ProviderError(f"Ollama HTTP {r.status_code}")
        return r.json()

    def _payload(self, model: str, messages: list[dict], options: dict, stream: bool) -> dict:
        opts = {k: v for k, v in {"temperature": options.get("temperature"),
                                  "num_predict": options.get("max_tokens")}.items() if v is not None}
        body = {"model": model, "messages": messages, "stream": stream,
                "keep_alive": self.keep_alive, "options": opts}
        if options.get("think") is not None:
            body["think"] = options["think"]
        return body

    async def chat(self, model: str, messages: list[dict], options: dict | None = None) -> str:
        if not model:
            raise ProviderError("Choose a local model from the list first.", 400, "MODEL_REQUIRED")
        try:
            r = await self.client.post(f"{self.base}/api/chat", json=self._payload(model, messages, options or {}, False))
        except httpx.TimeoutException:
            raise ProviderError("Ollama request timed out", 504, "PROVIDER_TIMEOUT")
        except httpx.HTTPError as e:
            raise ProviderError(f"Could not reach Ollama ({type(e).__name__})", 503, "PROVIDER_UNREACHABLE")
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code != 200:
            raise ProviderError(data.get("error") or f"Ollama HTTP {r.status_code}")
        return data.get("message", {}).get("content", "")

    async def stream_chat(self, model: str, messages: list[dict], options: dict | None = None) -> AsyncIterator[dict]:
        """Yields {'text': ...} / {'thinking': ...} chunks and a final {'done': True, ...stats}.
        Cancellation: closing this generator closes the HTTP stream, which makes Ollama stop generating."""
        try:
            async with self.client.stream("POST", f"{self.base}/api/chat",
                                          json=self._payload(model, messages, options or {}, True)) as r:
                if r.status_code != 200:
                    raw = await r.aread()
                    try:
                        msg = json.loads(raw).get("error")
                    except Exception:  # noqa: BLE001
                        msg = None
                    raise ProviderError(msg or f"Ollama HTTP {r.status_code}",
                                        404 if r.status_code == 404 else 502)
                async for line in r.aiter_lines():
                    if not line:
                        continue
                    d = json.loads(line)
                    if d.get("error"):
                        raise ProviderError(d["error"])
                    m = d.get("message", {})
                    if m.get("thinking"):
                        yield {"thinking": m["thinking"]}
                    if m.get("content"):
                        yield {"text": m["content"]}
                    if d.get("done"):
                        yield {"done": True, "finish_reason": d.get("done_reason", "stop"),
                               "eval_count": d.get("eval_count"), "eval_duration_ns": d.get("eval_duration"),
                               "prompt_eval_count": d.get("prompt_eval_count"),
                               "load_duration_ns": d.get("load_duration")}
        except httpx.TimeoutException:
            raise ProviderError("Ollama request timed out", 504, "PROVIDER_TIMEOUT")
        except httpx.HTTPError as e:
            raise ProviderError(f"Could not reach Ollama ({type(e).__name__})", 503, "PROVIDER_UNREACHABLE")
