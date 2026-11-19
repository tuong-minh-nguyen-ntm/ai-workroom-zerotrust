"""Complete /api/v1 router covering Health, Chat (SSE + Auto Router + RAG citations + Cancellation),
Models (Registry, Status, Load, Unload, Roles, Pin), Conversations, Documents & Hybrid RAG Search,
Agents & Tasks (Coding/Research/Automation + Approval/Cancel), System Dashboard, Settings & Diagnostics."""
import asyncio
import json
import platform
import time
import uuid
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..agents.service import AgentError
from ..config import settings
from ..core import app_settings, macos_controller, memory_manager, tailscale_manager
from ..providers.ollama_provider import ProviderError
from ..rag import service as rag_mod

router = APIRouter(prefix="/api/v1")
_active_streams: dict[str, asyncio.Event] = {}
_recent_metrics: list[dict] = []


def _record_metric(item: dict):
    _recent_metrics.append(item)
    if len(_recent_metrics) > 50:
        _recent_metrics.pop(0)


# ---------- H1. Health ----------
@router.get("/health")
async def health(request: Request):
    st = request.app.state
    try:
        db = "ok" if st.db.ping() else "error"
    except Exception:  # noqa: BLE001
        db = "error"
    oll = await st.ollama.health()
    s = app_settings.load(st.db)
    return {
        "status": "ok" if db == "ok" and oll["status"] == "reachable" else "degraded",
        "database": db,
        "providers": {"ollama": oll["status"], "mlx": "benchmark_only"},
        "ollama_version": oll.get("version"),
        "memory_state": memory_manager.state(s.memory_profile),
        "queue": st.queue.stats(),
    }


# ---------- H3. Models ----------
@router.get("/models")
async def list_models(request: Request):
    st = request.app.state
    return {
        "provider": "ollama",
        "capabilities": st.ollama.capabilities(),
        "models": await st.models.registry(),
        "roles": app_settings.load(st.db).roles.model_dump(),
    }


@router.get("/models/status")
async def models_status(request: Request):
    st = request.app.state
    s = app_settings.load(st.db)
    return {
        "provider": "ollama",
        "loaded": await st.ollama.loaded(),
        "active_requests": st.models.active,
        "pinned_models": s.pinned_models,
        "memory_state": memory_manager.state(s.memory_profile),
        "queue": st.queue.stats(),
    }


class ModelAction(BaseModel):
    model: str = Field(..., min_length=1)
    pin: bool | None = None


@router.post("/models/select")
async def select_model(request: Request, body: ModelAction):
    st = request.app.state
    if body.model != "auto":
        names = {m["name"] for m in await st.ollama.list_models()}
        if body.model not in names:
            raise HTTPException(404, f"Model '{body.model}' is not installed. Auto-download is disabled.")
    s = app_settings.save(st.db, {"default_model": body.model})
    st.db.audit("user", "model.select", body.model)
    return {"default_model": s.default_model}


@router.post("/models/load")
async def load_model(request: Request, body: ModelAction):
    st = request.app.state
    if body.pin is not None:
        s = app_settings.load(st.db)
        pins = set(s.pinned_models)
        (pins.add if body.pin else pins.discard)(body.model)
        app_settings.save(st.db, {"pinned_models": sorted(pins)})
    return await st.models.load(body.model)


@router.post("/models/unload")
async def unload_model(request: Request, body: ModelAction):
    return await request.app.state.models.unload(body.model)


@router.post("/models/pin")
async def pin_model(request: Request, body: ModelAction):
    st = request.app.state
    s = app_settings.load(st.db)
    pins = set(s.pinned_models)
    if body.pin or (body.pin is None and body.model not in pins):
        pins.add(body.model)
    else:
        pins.discard(body.model)
    saved = app_settings.save(st.db, {"pinned_models": sorted(pins)})
    st.db.audit("user", "model.pin", body.model, f"pinned={body.model in saved.pinned_models}")
    return {"pinned_models": saved.pinned_models}


@router.get("/models/roles")
async def get_roles(request: Request):
    return app_settings.load(request.app.state.db).roles.model_dump()


@router.patch("/models/roles")
async def patch_roles(request: Request, patch: dict):
    st = request.app.state
    s = app_settings.load(st.db)
    names = {m["name"] for m in await st.ollama.list_models()}
    new_roles = {**s.roles.model_dump(), **patch}
    for role, tag in new_roles.items():
        if tag not in names:
            raise HTTPException(400, f"Model '{tag}' for role '{role}' does not exist in Ollama.")
    saved = app_settings.save(st.db, {"roles": new_roles})
    st.db.audit("user", "models.roles.update", "", json.dumps(new_roles))
    return saved.roles.model_dump()


# ---------- H4. Conversations ----------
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
    if not request.app.state.db.delete_conversation(cid):
        raise HTTPException(404, "Conversation not found")
    request.app.state.db.audit("user", "conversation.delete", cid)
    return {"deleted": True}


# ---------- H2. Chat ----------
class ChatOptions(BaseModel):
    temperature: float | None = Field(None, ge=0, le=2)
    max_tokens: int | None = Field(None, ge=1, le=32768)
    think: bool | None = None
    task: str | None = None


class ChatRequest(BaseModel):
    conversation_id: str | None = None
    message: str = Field(..., min_length=1)
    provider: Literal["auto", "ollama"] = "auto"
    model: str = Field("auto", min_length=1)
    stream: bool = True
    use_rag: bool = False
    options: ChatOptions = ChatOptions()


def _history(db, cid: str, char_budget: int) -> list[dict]:
    conv = db.get_conversation(cid)
    msgs, used = [], 0
    for m in reversed(conv["messages"]):
        used += len(m["content"])
        if used > char_budget and msgs:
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
    s = app_settings.load(st.db)
    chosen_model, route_reason = st.models.route(body.message, body.model, body.options.task)

    if body.conversation_id:
        if not st.db.get_conversation(body.conversation_id):
            raise HTTPException(404, "Conversation not found")
        cid = body.conversation_id
    else:
        cid = st.db.create_conversation(body.message[:60])["id"]

    cites = []
    rag_sys_msg = None
    rag_ms = 0
    if body.use_rag:
        t_rag = time.monotonic()
        hits = await st.rag.search(body.message, s, top_k=s.rag_top_k)
        rag_ms = round((time.monotonic() - t_rag) * 1000)
        cites = rag_mod.citations(hits)
        if hits:
            rag_sys_msg = {"role": "system", "content": rag_mod.build_context(hits)}
        else:
            rag_sys_msg = {
                "role": "system",
                "content": "The user enabled RAG document search, but no matching excerpts were found in the local repository. State clearly that no evidence was found in the local documents before giving a general answer.",
            }

    st.db.add_message(cid, "user", body.message)
    ctx_limit = st.models.context_for(chosen_model)
    messages = _history(st.db, cid, min(settings.history_char_budget, ctx_limit * 3))
    if rag_sys_msg:
        messages = [rag_sys_msg, *messages]

    opts = body.options.model_dump()
    opts["max_tokens"] = min(opts.get("max_tokens") or s.max_output_tokens, s.max_output_tokens)
    opts = st.models.options_for(chosen_model, opts)
    rid = str(uuid.uuid4())

    if not body.stream:
        async with st.queue.slot(prompt=body.message, provider="ollama", model=chosen_model):
            await st.models.ensure(chosen_model)
            st.models.acquire(chosen_model)
            t0 = time.monotonic()
            try:
                text = await st.ollama.chat(chosen_model, messages, opts)
            finally:
                st.models.release(chosen_model)
        total_ms = round((time.monotonic() - t0) * 1000)
        st.db.add_message(cid, "assistant", text, provider="ollama", model=chosen_model, request_id=rid, finish_reason="stop")
        _record_metric({"request_id": rid, "model": chosen_model, "route": route_reason, "total_ms": total_ms, "rag_ms": rag_ms})
        return {
            "request_id": rid,
            "conversation_id": cid,
            "provider": "ollama",
            "model": chosen_model,
            "route_reason": route_reason,
            "text": text,
            "citations": cites,
        }

    cancel = asyncio.Event()

    async def gen():
        parts, finish, t0, ttft = [], "stop", time.monotonic(), None
        try:
            async with st.queue.slot(prompt=body.message, provider="ollama", model=chosen_model):
                await st.models.ensure(chosen_model)
                st.models.acquire(chosen_model)
                _active_streams[rid] = cancel
                try:
                    yield _sse(
                        "message_start",
                        {
                            "request_id": rid,
                            "conversation_id": cid,
                            "provider": "ollama",
                            "model": chosen_model,
                            "route_reason": route_reason,
                        },
                    )
                    if body.use_rag:
                        yield _sse("citations", {"items": cites, "rag_ms": rag_ms})
                    stream = st.ollama.stream_chat(chosen_model, messages, opts)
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
                                ttft = ttft or time.monotonic() - t0
                                yield _sse("thinking", {"text": ch["thinking"]})
                            elif ch.get("done"):
                                finish = ch["finish_reason"]
                                stats = ch
                    finally:
                        await stream.aclose()
                finally:
                    st.models.release(chosen_model)
            end = {
                "finish_reason": finish,
                "model": chosen_model,
                "ttft_ms": round(ttft * 1000) if ttft else None,
                "total_ms": round((time.monotonic() - t0) * 1000),
                "rag_ms": rag_ms,
            }
            if finish != "cancelled" and "stats" in locals() and stats.get("eval_duration_ns"):
                end["tokens_per_s"] = round(stats["eval_count"] / (stats["eval_duration_ns"] / 1e9), 1)
            _record_metric({"request_id": rid, **end})
            yield _sse("message_end", end)
        except ProviderError as e:
            finish = "error"
            yield _sse("error", {"code": e.code, "message": str(e)})
        finally:
            _active_streams.pop(rid, None)
            if parts:
                st.db.add_message(
                    cid, "assistant", "".join(parts), provider="ollama", model=chosen_model,
                    request_id=rid, finish_reason=finish,
                )

    return StreamingResponse(
        gen(), media_type="text/event-stream", headers={"cache-control": "no-store", "x-request-id": rid}
    )


@router.post("/chat/{request_id}/cancel")
async def cancel_chat(request_id: str):
    ev = _active_streams.get(request_id)
    if not ev:
        raise HTTPException(404, "No active generation with this request_id")
    ev.set()
    return {"cancelled": True}


# ---------- H5. Documents & RAG ----------
@router.post("/documents", status_code=201)
async def upload_document(request: Request, bg: BackgroundTasks, file: UploadFile = File(...), sync: bool = False):
    st = request.app.state
    data = await file.read()
    try:
        doc = st.rag.save_upload(file.filename or "document.txt", data)
    except rag_mod.RagError as e:
        raise HTTPException(e.status, str(e))
    s = app_settings.load(st.db)
    if sync:
        await st.rag.index(doc["id"], s)
        doc = st.rag.get(doc["id"])
    else:
        bg.add_task(st.rag.index, doc["id"], s)
    st.db.audit("user", "document.upload", doc["id"], doc["filename"])
    return doc


@router.get("/documents")
async def list_documents(request: Request, q: str | None = None):
    return {"items": request.app.state.rag.list(q)}


@router.get("/documents/{did}")
async def get_document(request: Request, did: str):
    d = request.app.state.rag.get(did)
    if not d:
        raise HTTPException(404, "Document not found")
    return d


@router.post("/documents/{did}/reindex")
async def reindex_document(request: Request, did: str):
    st = request.app.state
    if not st.rag.get(did):
        raise HTTPException(404, "Document not found")
    await st.rag.index(did, app_settings.load(st.db))
    st.db.audit("user", "document.reindex", did)
    return st.rag.get(did)


@router.delete("/documents/{did}")
async def delete_document(request: Request, did: str):
    if not request.app.state.rag.delete(did):
        raise HTTPException(404, "Document not found")
    request.app.state.db.audit("user", "document.delete", did)
    return {"deleted": True}


class SearchReq(BaseModel):
    query: str = Field(..., min_length=1)
    top_k: int | None = Field(None, ge=1, le=20)


@router.post("/search")
async def search_rag(request: Request, body: SearchReq):
    st = request.app.state
    s = app_settings.load(st.db)
    hits = await st.rag.search(body.query, s, body.top_k)
    return {"query": body.query, "items": hits, "citations": rag_mod.citations(hits)}


# ---------- H6. Agents & Tasks ----------
@router.get("/agents/tools")
async def list_tools(request: Request):
    return {"tools": request.app.state.agents.tools()}


@router.post("/agents/{agent_name}/run")
async def run_agent(request: Request, agent_name: str, payload: dict):
    if agent_name == "automation":
        ts_st = tailscale_manager.get_status(
            request.app.state.db, client_ip=_caller_ip(request), simulated_device_id=payload.get("caller_device_id")
        )
        if not ts_st["caller"]["is_admin"]:
            raise HTTPException(403, "Automation features are locked for users without an Administrator role.")
    try:
        return await request.app.state.agents.create_and_run(agent_name, payload)
    except AgentError as e:
        raise HTTPException(e.status, str(e))


@router.get("/tasks")
async def list_tasks(request: Request):
    return {"items": request.app.state.agents.list_tasks()}


@router.get("/tasks/{task_id}")
async def get_task(request: Request, task_id: str):
    t = request.app.state.agents.get_task(task_id)
    if not t:
        raise HTTPException(404, "Task not found")
    return t


@router.post("/tasks/{task_id}/cancel")
async def cancel_task(request: Request, task_id: str):
    try:
        return request.app.state.agents.cancel(task_id)
    except AgentError as e:
        raise HTTPException(e.status, str(e))


@router.post("/tasks/{task_id}/approve")
async def approve_task(request: Request, task_id: str):
    try:
        return await request.app.state.agents.approve(task_id)
    except AgentError as e:
        raise HTTPException(e.status, str(e))


# ---------- H7. System, Settings & Diagnostics ----------
@router.get("/system/memory")
async def sys_memory(request: Request):
    s = app_settings.load(request.app.state.db)
    return {
        **memory_manager.memory(),
        "state": memory_manager.state(s.memory_profile),
        "profile": s.memory_profile,
        "resident_models": await request.app.state.ollama.loaded(),
        "note": "48GB Unified Memory is shared across CPU, GPU, and macOS. size_vram from Ollama reflects allocated model memory.",
    }


@router.get("/system/storage")
async def sys_storage():
    return {**memory_manager.storage("/"), "data_dir": str(settings.data_dir)}


@router.get("/system/metrics")
async def sys_metrics(request: Request):
    st = request.app.state
    s = app_settings.load(st.db)
    return {
        "cpu": memory_manager.cpu(),
        "temperature": memory_manager.temperature(),
        "memory": memory_manager.memory(),
        "memory_state": memory_manager.state(s.memory_profile),
        "storage": memory_manager.storage("/"),
        "resident_models": await st.ollama.loaded(),
        "queue": st.queue.stats(),
        "recent_generations": _recent_metrics[-15:],
    }


# ---------- H8. Tailscale Connection & User Management ----------
def _caller_ip(request: Request) -> str:
    return (request.client.host if request.client else "127.0.0.1") or "127.0.0.1"


@router.get("/tailscale/status")
async def tailscale_status(request: Request, caller_device_id: str | None = None):
    return tailscale_manager.get_status(
        request.app.state.db, client_ip=_caller_ip(request), simulated_device_id=caller_device_id
    )


class TailscaleToggleReq(BaseModel):
    enabled: bool
    caller_device_id: str | None = None


@router.post("/tailscale/toggle")
async def tailscale_toggle(request: Request, body: TailscaleToggleReq):
    try:
        return tailscale_manager.toggle_tailscale(
            request.app.state.db,
            desired_on=body.enabled,
            client_ip=_caller_ip(request),
            caller_device_id=body.caller_device_id,
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))


@router.patch("/tailscale/users/{device_id}")
async def tailscale_update_user(request: Request, device_id: str, patch: dict):
    try:
        return tailscale_manager.update_user(
            request.app.state.db,
            target_id=device_id,
            patch=patch,
            client_ip=_caller_ip(request),
            caller_device_id=patch.get("caller_device_id"),
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))


@router.delete("/tailscale/users/{device_id}")
async def tailscale_delete_user(request: Request, device_id: str, caller_device_id: str | None = None):
    try:
        return tailscale_manager.delete_user(
            request.app.state.db,
            target_id=device_id,
            client_ip=_caller_ip(request),
            caller_device_id=caller_device_id,
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/system/tasks")
async def sys_tasks(request: Request):
    return {"queue": request.app.state.queue.stats(), "tasks": request.app.state.agents.list_tasks(20)}


@router.get("/queue")
async def get_queue(request: Request):
    return request.app.state.queue.stats()


@router.delete("/queue/{item_id}")
async def cancel_queued_item(request: Request, item_id: str):
    if not request.app.state.queue.cancel_waiting(item_id):
        raise HTTPException(404, "Question is no longer waiting in the queue or has already started processing.")
    return {"cancelled": True, "id": item_id}


# ---------- H9. Remote macOS Control (iPhone 16 Pro Max & MacBook Pro M4 Pro Only) ----------
@router.get("/macos/status")
async def macos_remote_status(request: Request, caller_device_id: str | None = None):
    st = request.app.state
    try:
        return await macos_controller.get_remote_status(
            st.db, st.ollama, client_ip=_caller_ip(request), caller_device_id=caller_device_id
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))


class MacOSControlReq(BaseModel):
    action: str = Field(..., min_length=1)
    params: dict = Field(default_factory=dict)
    caller_device_id: str | None = None


@router.post("/macos/control")
async def macos_remote_control(request: Request, body: MacOSControlReq):
    st = request.app.state
    try:
        return await macos_controller.execute_action(
            st.db,
            st.ollama,
            st.models,
            action=body.action,
            params=body.params,
            client_ip=_caller_ip(request),
            caller_device_id=body.caller_device_id,
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/system/diagnostics")
async def sys_diagnostics(request: Request):
    """Sanitized diagnostics export (no API keys, no user prompt/document content)."""
    st = request.app.state
    s = app_settings.load(st.db)
    errors = st.db.query("SELECT id,agent,status,error,updated_at FROM tasks WHERE status='failed' ORDER BY updated_at DESC LIMIT 10")
    return {
        "app_version": request.app.version,
        "macos_version": platform.mac_ver()[0] or platform.platform(),
        "python_version": platform.python_version(),
        "provider_health": await st.ollama.health(),
        "models": [{"name": m["name"], "size_bytes": m["size_bytes"], "quantization": m["quantization"]} for m in await st.ollama.list_models()],
        "resident_models": await st.ollama.loaded(),
        "memory": memory_manager.memory(),
        "memory_state": memory_manager.state(s.memory_profile),
        "storage": memory_manager.storage("/"),
        "recent_task_errors": errors,
    }


@router.get("/settings")
async def get_settings(request: Request):
    return app_settings.load(request.app.state.db).model_dump()


@router.patch("/settings")
async def update_settings(request: Request, patch: dict):
    try:
        saved = app_settings.save(request.app.state.db, patch)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, str(e))
    request.app.state.db.audit("user", "settings.update", "", json.dumps(list(patch.keys())))
    return saved.model_dump()


@router.post("/settings/reset")
async def reset_settings(request: Request):
    s = app_settings.reset(request.app.state.db)
    request.app.state.db.audit("user", "settings.reset")
    return s.model_dump()
