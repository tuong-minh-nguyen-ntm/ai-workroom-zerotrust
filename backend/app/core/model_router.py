"""Single-Host Model Router, Concurrency Limiter (10 Concurrent Users on M4 Pro 48GB),
Circuit Breaker, and PII-Safe Router Tracking.

Designed specifically for a single MacBook Pro M4 Pro (48GB Unified Memory) serving
~10 concurrent multi-device clients (Windows, Android, iOS, macOS, iPadOS):
- Enforces `max_concurrent_llm = 3` + bounded fair queue (`max_queue = 24`) to prevent
  KV-cache memory spikes / swap thrashing under 10-user bursts.
- Strict data-sensitivity policy: `internal` and `confidential` data NEVER fall back to cloud.
- Per-model Circuit Breaker: opens for 45s after 3 consecutive failures and routes to healthy
  local fallback model on `node_id = "mac-m4-pro"`.
- Tracks `model_requested`, `model_used`, `node_id`, `queue_wait_ms`, `latency_ms`, and token
  estimates in SQLite WAL (`router_traces`) with automatic PII masking.
"""
from __future__ import annotations

import asyncio
import sqlite3
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from ..config import settings
from . import pii_masker

NODE_ID_PRIMARY = "mac-m4-pro"
MAX_CONCURRENT_LLM = 3
MAX_QUEUE_DEPTH = 24
CB_FAILURE_THRESHOLD = 3
CB_COOLDOWN_SECONDS = 45.0

# Lean 3-Core Model lineup pinned in 48GB RAM (~16.5GB total):
#   - qwen2.5vl:7b  (6.0GB): Fast Q&A, classify, vision, UI control
#   - qwen3:14b     (9.3GB): Primary Vietnamese reasoning, RAG QA, SQL, reports
#   - bge-m3:latest (1.2GB): Semantic embeddings
# Heavy / multi-file / deep architecture tasks escalate to Antigravity (with user confirmation).
CORE_LOCAL_MODELS = ("qwen2.5vl:7b", "qwen3:14b", "bge-m3:latest")

TASK_MODEL_POLICY: dict[str, dict[str, Any]] = {
    "classify": {"primary": "qwen2.5vl:7b", "fallback": "qwen2.5vl:7b", "tier": "small_local"},
    "quick_qa": {"primary": "qwen2.5vl:7b", "fallback": "qwen2.5vl:7b", "tier": "small_local"},
    "crm_lookup": {"primary": "qwen2.5vl:7b", "fallback": "qwen2.5vl:7b", "tier": "small_local"},
    "document_qa": {"primary": "qwen3:14b", "fallback": "qwen2.5vl:7b", "tier": "large_local"},
    "sql_analysis": {"primary": "qwen3:14b", "fallback": "qwen2.5vl:7b", "tier": "large_local"},
    "deep_report": {"primary": "qwen3:14b", "fallback": "qwen2.5vl:7b", "tier": "large_local"},
    "heavy_escalation": {"primary": "antigravity", "fallback": "qwen3:14b", "tier": "antigravity"},
}


class ModelRouter:
    """Single-node M4 Pro 48GB model router with concurrency control, circuit breaker & trace store."""

    def __init__(
        self,
        db_path: Path | None = None,
        *,
        max_concurrent: int = MAX_CONCURRENT_LLM,
        max_queue: int = MAX_QUEUE_DEPTH,
    ):
        self.db_path = db_path or (settings.data_dir / "databases" / "orchestrator.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.max_concurrent = max_concurrent
        self.max_queue = max_queue
        self._sem = asyncio.Semaphore(max_concurrent)
        self._active = 0
        self._queued = 0
        self._cb_state: dict[str, dict[str, Any]] = {}
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=10000;")
        return conn

    def _ensure_schema(self) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS router_traces (
                    trace_id TEXT PRIMARY KEY,
                    ts REAL NOT NULL,
                    tenant_id TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    task_type TEXT NOT NULL,
                    data_sensitivity TEXT NOT NULL,
                    model_requested TEXT NOT NULL,
                    model_used TEXT NOT NULL,
                    node_id TEXT NOT NULL,
                    cloud_fallback_allowed INTEGER NOT NULL DEFAULT 0,
                    queue_wait_ms REAL NOT NULL DEFAULT 0,
                    latency_ms REAL NOT NULL DEFAULT 0,
                    prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    completion_tokens INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL,
                    error_masked TEXT
                )
                """
            )
            conn.commit()
        finally:
            conn.close()

    def _is_circuit_open(self, model_name: str) -> bool:
        st = self._cb_state.get(model_name)
        if not st:
            return False
        if st["failures"] >= CB_FAILURE_THRESHOLD:
            if time.monotonic() < st["open_until"]:
                return True
            # Half-open recovery
            st["failures"] = 0
        return False

    def record_failure(self, model_name: str) -> None:
        st = self._cb_state.setdefault(model_name, {"failures": 0, "open_until": 0.0})
        st["failures"] += 1
        if st["failures"] >= CB_FAILURE_THRESHOLD:
            st["open_until"] = time.monotonic() + CB_COOLDOWN_SECONDS

    def record_success(self, model_name: str) -> None:
        if model_name in self._cb_state:
            self._cb_state[model_name] = {"failures": 0, "open_until": 0.0}

    def select_route(
        self,
        *,
        task_type: str = "quick_qa",
        data_sensitivity: str = "internal",
        preferred_model: str | None = None,
    ) -> dict[str, Any]:
        """Selects model + node_id respecting data sensitivity and circuit breaker state."""
        policy = TASK_MODEL_POLICY.get(task_type, TASK_MODEL_POLICY["quick_qa"])
        requested = (preferred_model or policy["primary"]).strip()
        fallback = policy["fallback"]
        sensitivity = (data_sensitivity or "internal").strip().lower()
        cloud_allowed = sensitivity == "public"

        # Block cloud model names if sensitivity is internal/confidential
        is_cloud_requested = any(tok in requested.lower() for tok in ("gemini", "gpt-", "claude-", "openai"))
        if is_cloud_requested and not cloud_allowed:
            used = policy["primary"]
            reason = f"Cloud model '{requested}' blocked for {sensitivity} data; forced local '{used}'."
        elif self._is_circuit_open(requested):
            used = fallback
            reason = f"Circuit breaker OPEN for '{requested}'; routed to local fallback '{used}'."
        else:
            used = requested
            reason = f"Routed to primary local model '{used}' on {NODE_ID_PRIMARY}."

        return {
            "task_type": task_type,
            "data_sensitivity": sensitivity,
            "model_requested": requested,
            "model_used": used,
            "node_id": NODE_ID_PRIMARY,
            "cloud_fallback_allowed": cloud_allowed,
            "tier": policy["tier"],
            "reason": reason,
        }

    def get_capacity_status(self) -> dict[str, Any]:
        return {
            "node_id": NODE_ID_PRIMARY,
            "max_concurrent_llm": self.max_concurrent,
            "active_requests": self._active,
            "queued_requests": self._queued,
            "max_queue_depth": self.max_queue,
            "circuit_breakers": {
                m: {"failures": s["failures"], "open": self._is_circuit_open(m)}
                for m, s in self._cb_state.items()
            },
        }

    @asynccontextmanager
    async def acquire_slot(self):
        """Fair bounded concurrency gate for ~10 concurrent users on M4 Pro 48GB."""
        if self._queued >= self.max_queue:
            raise RuntimeError(
                f"Server busy: {self._queued} requests queued on {NODE_ID_PRIMARY}. Please retry shortly."
            )
        t_wait = time.perf_counter()
        self._queued += 1
        try:
            await self._sem.acquire()
        finally:
            self._queued -= 1

        wait_ms = round((time.perf_counter() - t_wait) * 1000.0, 3)
        self._active += 1
        try:
            yield wait_ms
        finally:
            self._active -= 1
            self._sem.release()

    def record_trace(
        self,
        *,
        tenant_id: str,
        actor: str,
        route_info: dict[str, Any],
        queue_wait_ms: float,
        latency_ms: float,
        prompt_text: str = "",
        completion_text: str = "",
        status: str = "ok",
        error: str | None = None,
    ) -> dict[str, Any]:
        trace_id = f"tr_{uuid.uuid4().hex[:12]}"
        ts = time.time()
        prompt_tokens = max(1, len(prompt_text) // 4) if prompt_text else 0
        completion_tokens = max(1, len(completion_text) // 4) if completion_text else 0
        err_masked = pii_masker.mask_text(error) if error else None

        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO router_traces (
                    trace_id, ts, tenant_id, actor, task_type, data_sensitivity,
                    model_requested, model_used, node_id, cloud_fallback_allowed,
                    queue_wait_ms, latency_ms, prompt_tokens, completion_tokens,
                    status, error_masked
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    trace_id,
                    ts,
                    tenant_id,
                    pii_masker.mask_text(actor),
                    route_info["task_type"],
                    route_info["data_sensitivity"],
                    route_info["model_requested"],
                    route_info["model_used"],
                    route_info["node_id"],
                    1 if route_info["cloud_fallback_allowed"] else 0,
                    round(queue_wait_ms, 3),
                    round(latency_ms, 3),
                    prompt_tokens,
                    completion_tokens,
                    status,
                    err_masked,
                ),
            )
            conn.commit()
        finally:
            conn.close()

        return {
            "trace_id": trace_id,
            "model_requested": route_info["model_requested"],
            "model_used": route_info["model_used"],
            "node_id": route_info["node_id"],
            "queue_wait_ms": round(queue_wait_ms, 3),
            "latency_ms": round(latency_ms, 3),
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "status": status,
        }

    def list_traces(self, limit: int = 50, tenant_id: str | None = None) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            if tenant_id:
                rows = conn.execute(
                    "SELECT * FROM router_traces WHERE tenant_id = ? ORDER BY ts DESC LIMIT ?",
                    (tenant_id, limit),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM router_traces ORDER BY ts DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


_default_router: ModelRouter | None = None


def get_model_router() -> ModelRouter:
    global _default_router
    if _default_router is None:
        _default_router = ModelRouter()
    return _default_router
