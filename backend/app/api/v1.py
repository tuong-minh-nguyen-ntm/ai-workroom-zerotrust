import asyncio
import json
import time
import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..config import settings
from ..providers.ollama_provider import ProviderError

router = APIRouter(prefix="/api/v1")
_active_streams: dict[str, asyncio.Event] = {}


# ---------- health / models ----------
@router.get("/health")
async def health(request: Request):
    st = request.app.state
    try:
        db = "ok" if st.db.ping() else "error"
    except Exception:  # noqa: BLE001
        db = "error"
    oll = await st.ollama.health()
    return {"status": "ok" if db == "ok" and oll["status"] == "reachable" else "degraded",
            "database": db, "providers": {"ollama": oll["status"], "mlx": "not_configured"},
            "ollama_version": oll.get("version"), "queue": st.queue.stats()}


@router.get("/models")
async def models(request: Request):
    p = request.app.state.ollama
    return {"provider": "ollama", "capabilities": p.capabilities(), "models": await p.list_models()}


@router.get("/models/status")
async def models_status(request: Request):
    return {"provider": "ollama", "loaded": await request.app.state.ollama.loaded(),
            "queue": request.app.state.queue.stats()}


# ---------- conversations ----------
class ConvCreate(BaseModel):
    title: str = Field("New chat", min_length=1, max_length=200)


@router.get("/conversations")
async def list_convs(request: Request, q: str | None = None):
    return {"items": request.app.state.db.list_conversations(q)}


@router.post("/conversations", status_code=201)
async def create_conv(request: Request, body: ConvCreate):
    return request.app.state.db.create_conversation(body.title)


@router.get("/conversations/{cid}")
async def get_conv(request: Request, cid: str):
    c = request.app.state.db.get_conversation(cid)
    if not c:
        raise HTTPException(404, "Conversation not found")
    return c


@router.patch("/conversations/{cid}")
async def rename_conv(request: Request, cid: str, body: ConvCreate):
    if not request.app.state.db.rename_conversation(cid, body.title):
        raise HTTPException(404, "Conversation not found")
    return {"id": cid, "title": body.title}


@router.delete("/conversations/{cid}")
async def delete_conv(request: Request, cid: str):
    # Frontend must confirm before calling (spec G3).
    if not request.app.state.db.delete_conversation(cid):
        raise HTTPException(404, "Conversation not found")
    return {"deleted": True}


# ---------- chat ----------
class ChatOptions(BaseModel):
    temperature: float | None = Field(None, ge=0, le=2)
    max_tokens: int | None = Field(None, ge=1, le=32768)
    think: bool | None = None


class ChatRequest(BaseModel):
    conversation_id: str | None = None
    message: str = Field(..., min_length=1)
    provider: Literal["auto", "ollama"] = "auto"
    model: str = Field(..., min_length=1, description="Exact Ollama tag; 'auto' routing arrives in Phase 2")
    stream: bool = True
    use_rag: bool = False
    options: ChatOptions = ChatOptions()


def _history(db, cid: str) -> list[dict]:
    """Newest-first trim by character budget (token-accurate trimming comes with Phase 2)."""
    conv = db.get_conversation(cid)
    msgs, used = [], 0
    for m in reversed(conv["messages"]):
        used += len(m["content"])
        if used > settings.history_char_budget and msgs:
            break
        msgs.append({"role": m["role"], "content": m["content"]})
    return list(reversed(msgs))


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/chat/completions")
async def chat(request: Request, body: ChatRequest):
    st = request.app.state
    if len(body.message) > settings.max_prompt_chars:
        raise HTTPException(413, f"Message exceeds {settings.max_prompt_chars} characters")
    if body.model == "auto":
        raise HTTPException(400, "Model 'auto' is not available until Phase 2 (Model Router). Pick an exact tag.")
    if body.use_rag:
        raise HTTPException(400, "RAG is not implemented yet (Phase 4).")
    if body.conversation_id:
        if not st.db.get_conversation(body.conversation_id):
            raise HTTPException(404, "Conversation not found")
        cid = body.conversation_id
    else:
        cid = st.db.create_conversation(body.message[:60])["id"]

    opts = body.options.model_dump()
    opts["max_tokens"] = min(opts["max_tokens"] or settings.default_max_output_tokens, settings.default_max_output_tokens)
    st.db.add_message(cid, "user", body.message)
    messages = _history(st.db, cid)
    rid = str(uuid.uuid4())

    if not body.stream:
        async with st.queue.slot():
            text = await st.ollama.chat(body.model, messages, opts)
        st.db.add_message(cid, "assistant", text, provider="ollama", model=body.model, request_id=rid, finish_reason="stop")
        return {"request_id": rid, "conversation_id": cid, "provider": "ollama", "model": body.model, "text": text}

    cancel = asyncio.Event()

    async def gen():
        parts, finish, t0, ttft = [], "stop", time.monotonic(), None
        try:
            async with st.queue.slot():
                _active_streams[rid] = cancel
                yield _sse("message_start", {"request_id": rid, "conversation_id": cid,
                                             "provider": "ollama", "model": body.model})
                stream = st.ollama.stream_chat(body.model, messages, opts)
                try:
                    async for ch in stream:
                        if cancel.is_set() or await request.is_disconnected():
                            finish = "cancelled"
                            break
                        if "text" in ch:
                            ttft = ttft or time.monotonic() - t0
                            parts.append(ch["text"])
                            yield _sse("token", {"text": ch["text"]})
                        elif "thinking" in ch:
                            yield _sse("thinking", {"text": ch["thinking"]})
                        elif ch.get("done"):
                            finish = ch["finish_reason"]
                            stats = ch
                finally:
                    await stream.aclose()  # closes HTTP stream -> Ollama stops generating
            end = {"finish_reason": finish, "ttft_ms": round(ttft * 1000) if ttft else None,
                   "total_ms": round((time.monotonic() - t0) * 1000)}
            if finish != "cancelled" and "stats" in locals() and stats.get("eval_duration_ns"):
                end["tokens_per_s"] = round(stats["eval_count"] / (stats["eval_duration_ns"] / 1e9), 1)
            yield _sse("message_end", end)
        except ProviderError as e:
            finish = "error"
            yield _sse("error", {"code": e.code, "message": str(e)})
        finally:
            _active_streams.pop(rid, None)
            if parts:
                st.db.add_message(cid, "assistant", "".join(parts), provider="ollama", model=body.model,
                                  request_id=rid, finish_reason=finish)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"cache-control": "no-store", "x-request-id": rid})


@router.post("/chat/{request_id}/cancel")
async def cancel_chat(request_id: str):
    ev = _active_streams.get(request_id)
    if not ev:
        raise HTTPException(404, "No active generation with this request_id")
    ev.set()
    return {"cancelled": True}
