import asyncio
import time
import uuid
from contextlib import asynccontextmanager

from ..providers.ollama_provider import ProviderError


class GenerationQueue:
    """Strictly processes 1 question at a time (`concurrent=1`); all other questions wait in a FIFO queue."""

    def __init__(self, concurrent: int = 1, queued: int = 30):
        self._sem = asyncio.Semaphore(concurrent)
        self._limit = concurrent + queued
        self.inflight = 0
        self.active = 0
        self._items: dict[str, dict] = {}

    @asynccontextmanager
    async def slot(self, prompt: str = "", provider: str = "ollama", model: str = "", user: str = ""):
        if self.inflight >= self._limit:
            raise ProviderError("Generation queue is full, please wait for pending questions to finish.", 429, "QUEUE_FULL")
        qid = uuid.uuid4().hex[:8]
        self.inflight += 1
        self._items[qid] = {
            "id": qid,
            "prompt": (prompt or "").strip()[:240],
            "provider": provider,
            "model": model,
            "user": user or "Local",
            "status": "waiting",
            "created_at": time.time(),
            "cancelled": False,
        }
        try:
            async with self._sem:
                item = self._items.get(qid)
                if item and item.get("cancelled"):
                    raise ProviderError("Question was cancelled from the waiting queue.", 499, "QUEUE_CANCELLED")
                self.active += 1
                if item:
                    item["status"] = "processing"
                    item["started_at"] = time.time()
                try:
                    yield qid
                finally:
                    self.active -= 1
        finally:
            self.inflight -= 1
            self._items.pop(qid, None)

    def cancel_waiting(self, qid: str) -> bool:
        item = self._items.get(qid)
        if not item or item.get("status") != "waiting":
            return False
        item["cancelled"] = True
        return True

    def stats(self) -> dict:
        now = time.time()
        processing = None
        waiting = []
        for it in self._items.values():
            if it.get("cancelled"):
                continue
            entry = {
                "id": it["id"],
                "prompt": it["prompt"],
                "provider": it["provider"],
                "model": it["model"],
                "user": it["user"],
                "status": it["status"],
                "wait_seconds": round(max(0.0, now - it["created_at"]), 1),
            }
            if it["status"] == "processing":
                processing = entry
            else:
                entry["position"] = len(waiting) + 1
                waiting.append(entry)
        return {
            "active": self.active,
            "queued": len(waiting),
            "limit": self._limit,
            "processing": processing,
            "waiting": waiting,
        }
