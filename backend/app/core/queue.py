import asyncio
from contextlib import asynccontextmanager

from ..providers.ollama_provider import ProviderError


class GenerationQueue:
    """Bounded queue: at most `concurrent` running + `queued` waiting; extra requests get 429."""

    def __init__(self, concurrent: int, queued: int):
        self._sem = asyncio.Semaphore(concurrent)
        self._limit = concurrent + queued
        self.inflight = 0
        self.active = 0

    @asynccontextmanager
    async def slot(self):
        if self.inflight >= self._limit:
            raise ProviderError("Generation queue is full, try again shortly.", 429, "QUEUE_FULL")
        self.inflight += 1
        try:
            async with self._sem:
                self.active += 1
                try:
                    yield
                finally:
                    self.active -= 1
        finally:
            self.inflight -= 1

    def stats(self) -> dict:
        return {"active": self.active, "queued": self.inflight - self.active, "limit": self._limit}
