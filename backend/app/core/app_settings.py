"""User-editable settings stored in SQLite, validated on write, resettable to defaults."""
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class Roles(BaseModel):
    chat: str = "qwen3:14b"  # Nemotron candidate after benchmark
    reasoning: str = "deepseek-r1:32b"
    coding: str = "qwen3-coder:30b"
    general: str = "gemma3:27b"  # also vision
    lightweight: str = "qwen3:14b"
    embedding: str = "bge-m3:latest"


class AppSettings(BaseModel):
    roles: Roles = Roles()
    default_model: str = "auto"
    memory_profile: Literal["conservative", "balanced", "manual"] = "conservative"
    max_output_tokens: int = Field(2048, ge=64, le=16384)
    default_context: int = Field(8192, ge=2048, le=131072)
    context_limits: dict[str, int] = {"qwen3:14b": 16384, "qwen3-coder:30b": 16384, "nemotron-3.5-lightning:latest": 16384}
    pinned_models: list[str] = []
    keep_alive: str = "5m"
    queue_limit: int = Field(2, ge=0, le=8)
    rag_top_k: int = Field(5, ge=1, le=20)
    rag_chunk_chars: int = Field(1200, ge=300, le=4000)
    rag_chunk_overlap: int = Field(150, ge=0, le=800)
    workspaces: list[str] = []  # roots the coding agent may read
    allowed_commands: list[str] = ["pytest", "python -m pytest", "npm test", "ruff check", "swift build"]
    web_research_enabled: bool = False
    browser_automation_enabled: bool = False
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


def load(db) -> AppSettings:
    return AppSettings(**(db.get_setting(KEY) or {}))


def save(db, data: dict) -> AppSettings:
    s = AppSettings(**{**load(db).model_dump(), **data})
    db.set_setting(KEY, s.model_dump())
    return s


def reset(db) -> AppSettings:
    db.delete_setting(KEY)
    return AppSettings()
