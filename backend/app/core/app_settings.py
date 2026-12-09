"""User-editable settings stored in SQLite, validated on write, resettable to defaults.
Configured for the 6-Specialist Ollama lineup on MacBook Pro M4 Pro (48GB Unified Memory):
  1) qwen2.5vl:7b     (~6 GB)  — Always-hot macOS Automation & Closed-Loop Vision Agent
  2) qwen3:14b        (9.3 GB) — Real-Time Web Search (Google, X, Facebook) & Fast News Synthesis
  3) qwen3-coder:30b  (18 GB)  — Coding Specialist
  4) gemma3:27b       (17 GB)  — Essay Writing & Natural Vietnamese Specialist
  5) deepseek-r1:32b  (19 GB)  — Deep Research & Academic Reasoning Specialist
  6) bge-m3:latest    (1.2 GB) — Active 10-Block Memory & RAG Embeddings
"""
from typing import Literal

from pydantic import BaseModel, Field, field_validator

RETIRED_MODELS = {"inkling-2-mini:latest", "nemotron-3.5-lightning:latest"}
DEFAULT_FAST_VISION_MODEL = "qwen2.5vl:7b"


class Roles(BaseModel):
    chat: str = "qwen2.5vl:7b"
    automation: str = "qwen2.5vl:7b"
    vision: str = "qwen2.5vl:7b"
    search: str = "qwen3:14b"
    lightweight: str = "qwen3:14b"
    coding: str = "qwen3-coder:30b"
    writing: str = "gemma3:27b"
    general: str = "gemma3:27b"
    reasoning: str = "deepseek-r1:32b"
    embedding: str = "bge-m3:latest"


class AppSettings(BaseModel):
    roles: Roles = Roles()
    default_model: str = "auto"
    memory_profile: Literal["conservative", "balanced", "manual"] = "conservative"
    max_output_tokens: int = Field(2048, ge=64, le=16384)
    default_context: int = Field(8192, ge=2048, le=131072)
    context_limits: dict[str, int] = {
        "qwen2.5vl:7b": 16384,
        "qwen3:14b": 16384,
        "qwen3-coder:30b": 16384,
        "gemma3:27b": 16384,
        "deepseek-r1:32b": 16384,
    }
    pinned_models: list[str] = []
    keep_alive: str = "5m"
    queue_limit: int = Field(2, ge=0, le=8)
    rag_top_k: int = Field(5, ge=1, le=20)
    rag_chunk_chars: int = Field(1200, ge=300, le=4000)
    rag_chunk_overlap: int = Field(150, ge=0, le=800)
    workspaces: list[str] = []  # roots the coding agent may read
    allowed_commands: list[str] = ["pytest", "python -m pytest", "npm test", "ruff check", "swift build"]
    web_research_enabled: bool = True
    browser_automation_enabled: bool = True
    log_prompts: bool = False

    @field_validator("context_limits")
    @classmethod
    def _ctx(cls, v):
        for k, n in v.items():
            if not 2048 <= n <= 262144:
                raise ValueError(f"context limit for {k} out of range")
        return v

    @field_validator("workspaces")
    @classmethod
    def _ws(cls, v):
        from pathlib import Path
        home = Path.home().resolve()
        out = []
        for p in v:
            rp = Path(p).expanduser().resolve()
            if rp == home or rp == Path("/") or not rp.is_dir() or home not in rp.parents:
                raise ValueError(f"workspace must be an existing folder inside home (not home itself): {p}")
            out.append(str(rp))
        return out


KEY = "app_settings"


def _migrate_retired(raw: dict) -> tuple[dict, bool]:
    """Seamlessly replace retired heavy models (inkling-2-mini, nemotron-3.5-lightning) with qwen2.5vl:7b."""
    changed = False
    if not isinstance(raw, dict):
        return {}, False
    data = dict(raw)
    if data.get("default_model") in RETIRED_MODELS:
        data["default_model"] = "auto"
        changed = True
    roles = data.get("roles")
    if isinstance(roles, dict):
        roles = dict(roles)
        for k, v in list(roles.items()):
            if v in RETIRED_MODELS:
                roles[k] = DEFAULT_FAST_VISION_MODEL
                changed = True
        data["roles"] = roles
    ctx = data.get("context_limits")
    if isinstance(ctx, dict):
        new_ctx = {k: v for k, v in ctx.items() if k not in RETIRED_MODELS}
        if len(new_ctx) != len(ctx):
            new_ctx.setdefault(DEFAULT_FAST_VISION_MODEL, 16384)
            data["context_limits"] = new_ctx
            changed = True
    pins = data.get("pinned_models")
    if isinstance(pins, list):
        new_pins = [p for p in pins if p not in RETIRED_MODELS]
        if len(new_pins) != len(pins):
            data["pinned_models"] = new_pins
            changed = True
    return data, changed


def load(db) -> AppSettings:
    raw = db.get_setting(KEY) or {}
    migrated, changed = _migrate_retired(raw)
    s = AppSettings(**migrated)
    if changed:
        db.set_setting(KEY, s.model_dump())
    return s


def save(db, data: dict) -> AppSettings:
    s = AppSettings(**{**load(db).model_dump(), **data})
    db.set_setting(KEY, s.model_dump())
    return s


def reset(db) -> AppSettings:
    db.delete_setting(KEY)
    return AppSettings()
