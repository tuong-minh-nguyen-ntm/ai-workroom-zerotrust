"""In-process Real-Time Companion Event Bus for SSE streaming to iPhone 16 Pro Max."""
from __future__ import annotations

import asyncio
import json
import time
from collections import deque
from typing import AsyncIterator

_subscribers: set[asyncio.Queue] = set()
_recent_events: deque[dict] = deque(maxlen=60)


def publish(event_type: str, payload: dict) -> dict:
    evt = {
        "type": event_type,
        "ts": time.time(),
        "payload": payload,
    }
    _recent_events.append(evt)
    dead: list[asyncio.Queue] = []
    for q in list(_subscribers):
        try:
            q.put_nowait(evt)
        except asyncio.QueueFull:
            try:
                q.get_nowait()
                q.put_nowait(evt)
            except Exception:  # noqa: BLE001
                dead.append(q)
        except Exception:  # noqa: BLE001
            dead.append(q)
    for q in dead:
        _subscribers.discard(q)
    return evt


def recent(limit: int = 20) -> list[dict]:
    items = list(_recent_events)
    return items[-limit:]


async def stream_sse() -> AsyncIterator[str]:
    q: asyncio.Queue = asyncio.Queue(maxsize=64)
    _subscribers.add(q)
    try:
        hello = {"type": "connected", "ts": time.time(), "payload": {"status": "online"}}
        yield f"event: connected\ndata: {json.dumps(hello, ensure_ascii=False)}\n\n"
        while True:
            try:
                evt = await asyncio.wait_for(q.get(), timeout=15.0)
                etype = evt.get("type", "event")
                yield f"event: {etype}\ndata: {json.dumps(evt, ensure_ascii=False)}\n\n"
            except asyncio.TimeoutError:
                yield f": heartbeat {int(time.time())}\n\n"
    finally:
        _subscribers.discard(q)
