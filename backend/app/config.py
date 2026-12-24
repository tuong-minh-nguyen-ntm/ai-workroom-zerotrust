from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

import os
FRONTEND_DIR = Path(os.environ.get("WORKROOM_FRONTEND_DIR") or Path(__file__).resolve().parents[2])  # 01_Workroom/


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=FRONTEND_DIR / "backend" / ".env", extra="ignore")

    app_host: str = "127.0.0.1"
    app_port: int = 4173  # same port as old Node bridge so MCP server keeps working
    app_log_level: str = "INFO"

    data_dir: Path = Path("~/Library/Application Support/LocalAI").expanduser()

    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_keep_alive: str = "30m"
    ollama_timeout_s: float = 300.0

    splash_base_url: str = "http://127.0.0.1:8000"
    splash_default_model: str = "unsloth/Qwen4-35B-A3B-GGUF:UD-Q4_K_M"

    codex_bin: str = "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"

    max_concurrent_generations: int = 3
    max_queued_generations: int = 30
    default_max_output_tokens: int = 2048
    max_prompt_chars: int = 12000
    history_char_budget: int = 24000  # crude token budget (~6k tokens) until Phase 2 tokenizer

    @field_validator("data_dir", mode="before")
    @classmethod
    def _expand(cls, v):
        return Path(str(v)).expanduser()

    @field_validator("app_host")
    @classmethod
    def _loopback_only(cls, v):
        import os

        if os.environ.get("WORKROOM_CONTAINER") == "1" and v in ("0.0.0.0", "::"):
            return v
        if v not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("APP_HOST must be loopback (spec A1.10)")
        return v

    @property
    def db_path(self) -> Path:
        return self.data_dir / "databases" / "localai.db"


settings = Settings()
