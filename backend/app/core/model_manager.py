"""Model registry + router + safe load/unload. Policy: one large LLM resident; never unload a model with an
active request; pinned models are never auto-unloaded; no new load in critical memory state; never pulls models."""
import asyncio
import re

from ..providers.ollama_provider import ProviderError
from . import app_settings, memory_manager

EMBED_HINT = re.compile(r"embed|bge|nomic|e5", re.I)
CODE_HINT = re.compile(r"```|\b(def|class|function|import|traceback|stack trace|bug|refactor|compile|regex|sql|python|javascript|typescript|swift|code)\b", re.I)
REASON_HINT = re.compile(r"\b(prove|step by step|why|analy[sz]e|reason|plan|compare|chứng minh|phân tích|so sánh|tại sao|lập kế hoạch)\b", re.I)


class ModelManager:
    def __init__(self, ollama, db):
        self.ollama, self.db = ollama, db
        self.lock = asyncio.Lock()
        self.active: dict[str, int] = {}
        self._meta: dict[str, dict] = {}

    def settings(self):
        return app_settings.load(self.db)

    async def metadata(self, name: str) -> dict:
        if name not in self._meta:
            self._meta[name] = await self.ollama.show(name)
        return self._meta[name]

    async def registry(self) -> list[dict]:
        s = self.settings()
        models = await self.ollama.list_models()
        loaded = {m["name"]: m for m in await self.ollama.loaded()}
        roles = s.roles.model_dump()
        out = []
        for m in models:
            meta = await self.metadata(m["name"])
            out.append({**m, **meta, "provider": "ollama",
                        "state": "loaded" if m["name"] in loaded else "unloaded",
                        "size_vram": loaded.get(m["name"], {}).get("size_vram"),
                        "roles": [r for r, v in roles.items() if v == m["name"]],
                        "pinned": m["name"] in s.pinned_models,
                        "active_requests": self.active.get(m["name"], 0),
                        "context_limit": self.context_for(m["name"], meta)})
        return out

    def context_for(self, name: str, meta: dict | None = None) -> int:
        s = self.settings()
        ctx = s.context_limits.get(name, s.default_context)
        native = (meta or self._meta.get(name, {})).get("context_length")
        return min(ctx, native) if native else ctx

    def route(self, message: str, requested: str, task: str | None = None, has_image: bool = False) -> tuple[str, str]:
        """Return (model, reason). Exact tag passes through (unless it is an embedding model); 'auto' uses heuristics."""
        roles = self.settings().roles
        if requested and requested != "auto" and not EMBED_HINT.search(requested):
            return requested, "explicit"
        if task in ("chat", "reasoning", "coding", "general", "lightweight"):
            return getattr(roles, task), f"task={task}"
        if has_image:
            return roles.general, "image->general(vision)"
        if CODE_HINT.search(message):
            return roles.coding, "auto:code-keywords"
        if REASON_HINT.search(message) and len(message) > 80:
            return roles.reasoning, "auto:reasoning-keywords"
        return roles.chat, "auto:default-chat"

    async def ensure(self, model: str) -> None:
        """Prepare to run `model`: validate it exists, enforce memory + one-large-model policy."""
        async with self.lock:
            names = {m["name"] for m in await self.ollama.list_models()}
            if model not in names:
                raise ProviderError(f"Model '{model}' is not installed. Auto-download is disabled; install it manually.",
                                    404, "MODEL_NOT_INSTALLED")
            loaded = [m["name"] for m in await self.ollama.loaded()]
            if model in loaded:
                return
            s = self.settings()
            if memory_manager.state(s.memory_profile) == "critical":
                raise ProviderError("Memory pressure is critical; refusing to load a new model.", 503, "MEMORY_CRITICAL")
            for other in loaded:
                if EMBED_HINT.search(other):
                    continue  # small embedding model may co-reside
                if other in s.pinned_models:
                    if s.memory_profile != "manual":
                        raise ProviderError(f"'{other}' is pinned and resident; unpin it before switching to '{model}'.",
                                            409, "MODEL_PINNED")
                    continue
                if self.active.get(other):
                    raise ProviderError(f"'{other}' is busy; try again after it finishes.", 409, "MODEL_BUSY")
                await self.ollama.unload(other)
                self.db.audit("system", "model.unload", other, f"switch to {model}")

    async def load(self, model: str) -> dict:
        await self.ensure(model)
        await self.ollama.load(model, self.context_for(model, await self.metadata(model)), self.keep_alive(model))
        self.db.audit("user", "model.load", model)
        return {"loaded": model}

    async def unload(self, model: str) -> dict:
        async with self.lock:
            if self.active.get(model):
                raise ProviderError(f"'{model}' has active requests.", 409, "MODEL_BUSY")
            await self.ollama.unload(model)
        self.db.audit("user", "model.unload", model)
        return {"unloaded": model}

    def keep_alive(self, model: str) -> str | int:
        s = self.settings()
        return -1 if model in s.pinned_models else s.keep_alive

    def options_for(self, model: str, opts: dict) -> dict:
        return {**opts, "num_ctx": self.context_for(model), "keep_alive": self.keep_alive(model)}

    def acquire(self, model: str):
        self.active[model] = self.active.get(model, 0) + 1

    def release(self, model: str):
        self.active[model] = max(0, self.active.get(model, 1) - 1)
