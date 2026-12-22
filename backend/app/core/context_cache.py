"""Lightweight TTL + LRU Context Cache for Vault documents & RAG prefixes.

Speeds up repeated queries against large Database Vault documents and reduces
redundant token overhead across both local Ollama and Gemini calls.
"""
from __future__ import annotations

import hashlib
import threading
import time
from collections import OrderedDict
from typing import Any


class ContextCache:
    """Thread-safe in-memory LRU+TTL context cache with hit/miss telemetry."""

    def __init__(self, max_entries: int = 128, default_ttl_seconds: float = 900.0):
        self.max_entries = max(8, int(max_entries))
        self.default_ttl_seconds = max(30.0, float(default_ttl_seconds))
        self._lock = threading.Lock()
        self._items: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self.hits = 0
        self.misses = 0

    @staticmethod
    def make_key(namespace: str, content: str, extra: str = "") -> str:
        raw = f"{namespace}|{extra}|{content}".encode("utf-8", errors="ignore")
        return hashlib.sha256(raw).hexdigest()[:24]

    def get(self, key: str) -> Any | None:
        now = time.time()
        with self._lock:
            entry = self._items.get(key)
            if not entry:
                self.misses += 1
                return None
            if entry["expires_at"] <= now:
                del self._items[key]
                self.misses += 1
                return None
            self._items.move_to_end(key)
            entry["hits"] += 1
            self.hits += 1
            return entry["value"]

    def set(
        self,
        key: str,
        value: Any,
        *,
        namespace: str = "rag",
        ttl_seconds: float | None = None,
        approx_tokens: int = 0,
    ) -> None:
        ttl = self.default_ttl_seconds if ttl_seconds is None else max(5.0, float(ttl_seconds))
        now = time.time()
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
            self._items[key] = {
                "value": value,
                "namespace": namespace,
                "created_at": now,
                "expires_at": now + ttl,
                "hits": 0,
                "approx_tokens": max(0, int(approx_tokens)),
            }
            while len(self._items) > self.max_entries:
                self._items.popitem(last=False)

    def invalidate_namespace(self, namespace: str) -> int:
        with self._lock:
            to_del = [k for k, v in self._items.items() if v.get("namespace") == namespace]
            for k in to_del:
                del self._items[k]
            return len(to_del)

    def clear(self) -> int:
        with self._lock:
            n = len(self._items)
            self._items.clear()
            return n

    def stats(self) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            # Prune expired passively
            expired = [k for k, v in self._items.items() if v["expires_at"] <= now]
            for k in expired:
                del self._items[k]
            total = self.hits + self.misses
            tokens_saved = sum(v.get("approx_tokens", 0) * v.get("hits", 0) for v in self._items.values())
            return {
                "entries": len(self._items),
                "max_entries": self.max_entries,
                "hits": self.hits,
                "misses": self.misses,
                "hit_rate": round((self.hits / total) * 100.0, 1) if total else 0.0,
                "approx_tokens_saved": tokens_saved,
                "default_ttl_seconds": self.default_ttl_seconds,
            }


_default_cache: ContextCache | None = None


def get_context_cache() -> ContextCache:
    global _default_cache
    if _default_cache is None:
        _default_cache = ContextCache()
    return _default_cache
