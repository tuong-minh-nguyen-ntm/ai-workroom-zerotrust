"""Model registry + 6-Specialist 3-Tier Smart Router + Smart RAM Policy for MacBook Pro M4 Pro (48GB).

Lineup ("Bộ 6 Chuyên Gia"):
  - Always-hot (~7.2 GB total): qwen2.5vl:7b (Vision & macOS Automation, keep_alive=30m) + bge-m3:latest (Embeddings)
  - On-demand Specialists (auto-unload after 5m via keep_alive="5m"):
      * qwen3:14b        (9.3 GB) — Real-Time Web Search (Google, X, Facebook) & Fast News Synthesis
      * qwen3-coder:30b  (18 GB)  — Coding & Refactoring Specialist
      * gemma3:27b       (17 GB)  — Essay Writing & Natural Vietnamese Specialist
      * deepseek-r1:32b  (19 GB)  — Deep Research & Academic Reasoning Specialist
"""
import asyncio
import re

from ..providers.ollama_provider import ProviderError
from . import app_settings, memory_manager

EMBED_HINT = re.compile(r"embed|bge|nomic|e5", re.I)
ALWAYS_HOT_MODELS = {"qwen2.5vl:7b"}
LARGE_SPECIALIST_MODELS = {"qwen3-coder:30b", "gemma3:27b", "deepseek-r1:32b"}

SEARCH_HINT = re.compile(
    r"(?:\b(google|twitter|x\.com|facebook|fb\.com|search|news|latest|today|weather|price)\b|"
    r"tìm\s+kiếm|tra\s+google|tìm\s+trên\s+mạng|tìm\s+thông\s+tin|tin\s+tức|tin\s+mới|hôm\s+nay|"
    r"giá\s+vàng|tỷ\s+giá|trên\s+x\b|trên\s+facebook|trên\s+fb\b|mạng\s+xã\s+hội|tổng\s+hợp\s+tin)",
    re.I,
)
CODE_HINT = re.compile(
    r"```|\b(def|class|function|import|traceback|stack trace|bug|refactor|compile|regex|sql|python|"
    r"javascript|typescript|swift|code|coding|viết\s+code|lập\s+trình|sửa\s+lỗi\s+code|api|fastapi|pytest)\b",
    re.I,
)
WRITING_HINT = re.compile(
    r"(?:\b(essay|article|blog|copywriting|rewrite|translate|proofread|story|poem|speech|email\s+draft)\b|"
    r"viết\s+luận|viet\s+luan|viết\s+bài|viet\s+bai|bài\s+luận|bài\s+viết|diễn\s+đạt|dịch\s+sang\s+tiếng\s+việt|dịch\s+tự\s+nhiên|"
    r"soạn\s+văn|soạn\s+email|biên\s+tập|văn\s+phong|viết\s+thư|kịch\s+bản|nội\s+dung\s+marketing)",
    re.I,
)
REASON_HINT = re.compile(
    r"(?:\b(prove|theorem|step\s+by\s+step|research|academic|hypothesis|analyze|analyse|architecture|trade-?off|compare|strategy)\b|"
    r"chứng\s+minh|chung\s+minh|nghiên\s+cứu\s+sâu|nghien\s+cuu\s+sau|học\s+thuật|hoc\s+thuat|lập\s+luận|lap\s+luan|"
    r"phân\s+tích\s+sâu|phan\s+tich\s+sau|so\s+sánh\s+chi\s+tiết|tại\s+sao|lập\s+kế\s+hoạch\s+chiến\s+lược)",
    re.I,
)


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
            out.append({
                **m,
                **meta,
                "provider": "ollama",
                "state": "loaded" if m["name"] in loaded else "unloaded",
                "size_vram": loaded.get(m["name"], {}).get("size_vram"),
                "roles": [r for r, v in roles.items() if v == m["name"]],
                "pinned": m["name"] in s.pinned_models,
                "active_requests": self.active.get(m["name"], 0),
                "context_limit": self.context_for(m["name"], meta),
                "keep_alive": self.keep_alive(m["name"]),
            })
        return out

    def context_for(self, name: str, meta: dict | None = None) -> int:
        s = self.settings()
        ctx = s.context_limits.get(name, s.default_context)
        native = (meta or self._meta.get(name, {})).get("context_length")
        return min(ctx, native) if native else ctx

    def route_detailed(self, message: str, requested: str, task: str | None = None, has_image: bool = False) -> dict:
        """6-Specialist 3-Tier Smart Model Router for MacBook Pro M4 Pro (48GB RAM)."""
        roles = self.settings().roles
        msg = (message or "").strip()
        escalate_hint = bool(re.search(r"\b(antigravity|frontier|multi-repo|deep audit|toàn bộ dự án)\b", msg, re.I))

        if requested and requested != "auto" and not EMBED_HINT.search(requested):
            if requested not in app_settings.RETIRED_MODELS:
                return {"model": requested, "reason": "explicit", "tier": "explicit", "escalate_recommended": escalate_hint}

        if task in ("chat", "automation", "vision", "search", "lightweight", "coding", "writing", "general", "reasoning"):
            m = getattr(roles, task)
            tier = "tier2_specialist" if task in ("coding", "writing", "reasoning") else ("tier1_vision" if task in ("vision", "automation") else "tier1_search")
            return {"model": m, "reason": f"task={task}", "tier": tier, "escalate_recommended": escalate_hint}

        if has_image:
            return {"model": roles.vision, "reason": "tier1:vision-automation(7b)", "tier": "tier1_vision", "escalate_recommended": False}

        if CODE_HINT.search(msg):
            return {"model": roles.coding, "reason": "tier2:coding-specialist(30b)", "tier": "tier2_specialist", "escalate_recommended": escalate_hint}

        if SEARCH_HINT.search(msg):
            return {"model": roles.search, "reason": "tier1.5:web-social-search(14b)", "tier": "tier1_search", "escalate_recommended": False}

        if WRITING_HINT.search(msg):
            return {"model": roles.writing, "reason": "tier2:writing-vietnamese(27b)", "tier": "tier2_specialist", "escalate_recommended": False}

        if REASON_HINT.search(msg) and len(msg) > 45:
            return {"model": roles.reasoning, "reason": "tier2:deep-research-reasoning(32b)", "tier": "tier2_specialist", "escalate_recommended": escalate_hint}

        return {"model": roles.chat, "reason": "tier1:fast-always-hot(7b)", "tier": "tier1_fast", "escalate_recommended": escalate_hint}

    def route(self, message: str, requested: str, task: str | None = None, has_image: bool = False) -> tuple[str, str]:
        """Return (model, reason). Backwards-compatible wrapper around 6-Specialist Smart Router."""
        d = self.route_detailed(message, requested, task=task, has_image=has_image)
        return d["model"], d["reason"]

    async def ensure(self, model: str) -> None:
        """Prepare to run `model`: validate it exists, keep lightweight qwen2.5vl:7b (~6GB) + bge-m3 (~1.2GB)
        co-resident smoothly while ensuring only ONE large specialist (17-19GB) is loaded at a time."""
        deadline = asyncio.get_event_loop().time() + 35.0
        while True:
            busy_other = None
            async with self.lock:
                names = {m["name"] for m in await self.ollama.list_models()}
                if model not in names:
                    raise ProviderError(
                        f"Model '{model}' is not installed. Auto-download is disabled; install it manually.",
                        404,
                        "MODEL_NOT_INSTALLED",
                    )
                loaded = [m["name"] for m in await self.ollama.loaded()]
                if model in loaded:
                    return
                s = self.settings()
                if memory_manager.state(s.memory_profile) == "critical":
                    raise ProviderError("Memory pressure is critical; refusing to load a new model.", 503, "MEMORY_CRITICAL")
                for other in loaded:
                    if EMBED_HINT.search(other):
                        continue  # 1.2GB bge-m3 always co-resides
                    # Keep always-hot 6GB qwen2.5vl:7b co-resident on 48GB RAM unless memory is elevated
                    if other in ALWAYS_HOT_MODELS and memory_manager.state(s.memory_profile) == "normal":
                        continue
                    if other in s.pinned_models:
                        if s.memory_profile != "manual":
                            raise ProviderError(
                                f"'{other}' is pinned and resident; unpin it before switching to '{model}'.",
                                409,
                                "MODEL_PINNED",
                            )
                        continue
                    if self.active.get(other):
                        busy_other = other
                        break
                    await self.ollama.unload(other)
                    self.db.audit("system", "model.unload", other, f"switch to {model}")
                if not busy_other:
                    return
            if asyncio.get_event_loop().time() >= deadline:
                raise ProviderError(f"'{busy_other}' is busy; try again after it finishes.", 409, "MODEL_BUSY")
            await asyncio.sleep(0.25)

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
        if model in s.pinned_models:
            return -1
        if model in ALWAYS_HOT_MODELS:
            return "30m"  # ~6 GB stays responsive in 48GB RAM
        if EMBED_HINT.search(model):
            return "30m"  # ~1.2 GB bge-m3 stays ready for 10-block memory
        # All large specialists (qwen3:14b, qwen3-coder:30b, gemma3:27b, deepseek-r1:32b) auto-release after 5m!
        return "5m" if model in LARGE_SPECIALIST_MODELS else s.keep_alive

    def options_for(self, model: str, opts: dict) -> dict:
        return {**opts, "num_ctx": self.context_for(model), "keep_alive": self.keep_alive(model)}

    def acquire(self, model: str):
        self.active[model] = self.active.get(model, 0) + 1

    def release(self, model: str):
        self.active[model] = max(0, self.active.get(model, 1) - 1)
