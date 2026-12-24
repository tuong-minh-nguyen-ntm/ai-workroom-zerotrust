"""Complete /api/v1 router covering Health, Chat (SSE + Auto Router + RAG citations + Cancellation),
Models (Registry, Status, Load, Unload, Roles, Pin), Conversations, Documents & Hybrid RAG Search,
Agents & Tasks (Coding/Research/Automation + Approval/Cancel), System Dashboard, Settings & Diagnostics."""
import asyncio
import json
import platform
import time
import uuid
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field

from ..agents.service import AgentError
from ..config import settings
from ..core import (
    antigravity_bridge,
    app_settings,
    auth_context,
    companion_events,
    connectors,
    macos_controller,
    macos_screen,
    memory_manager,
    memory_store,
    mission_scheduler,
    risk_gate,
    tailscale_manager,
    vision_agent,
    web_research,
    workstation_sync,
)
from . import legacy as legacy_api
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
    from ..providers import splash as splash_provider

    st = request.app.state
    try:
        db = "ok" if st.db.ping() else "error"
    except Exception:  # noqa: BLE001
        db = "error"
    oll = await st.ollama.health()
    sp = await splash_provider.health()
    s = app_settings.load(st.db)
    return {
        "status": "ok" if db == "ok" and oll["status"] == "reachable" else "degraded",
        "database": db,
        "providers": {"ollama": oll["status"], "splash": sp["status"], "mlx": "benchmark_only"},
        "ollama_version": oll.get("version"),
        "splash_models": sp.get("models", []),
        "memory_state": memory_manager.state(s.memory_profile),
        "queue": st.queue.stats(),
    }


# ---------- H3. Models ----------
@router.get("/models")
async def list_models(request: Request):
    from ..providers import splash as splash_provider

    st = request.app.state
    models = list(await st.models.registry())
    sp = await splash_provider.health()
    for mid in (sp.get("models") or [settings.splash_default_model]):
        models.insert(0, {
            "name": f"splash:{mid}",
            "display_name": "Qwen4 35B-A3B (Splash)",
            "provider": "splash",
            "status": "loaded" if sp.get("connected") else "offline",
            "capabilities": {"streaming": True, "thinking_effort": True, "openai_compat": True},
        })
    return {
        "provider": "ollama+splash",
        "capabilities": st.ollama.capabilities(),
        "models": models,
        "splash": sp,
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



@router.post("/macos/upload-db")
async def macos_upload_db(
    request: Request,
    file: UploadFile = File(...),
    folder: str | None = None,
    tag: str | None = None,
    tenant_id: str = "default",
    access_level: int | None = None,
    caller_device_id: str | None = None,
):
    st = request.app.state
    caller = auth_context.current_device.get()
    if caller and caller.get("zone") == "team_session":
        caller_lvl = int(caller.get("access_level", 1))
        actor_label = caller.get("username") or caller.get("display_name") or "staff"
    else:
        try:
            macos_controller.verify_macos_control_permission(st.db, _caller_ip(request), caller_device_id)
        except PermissionError as e:
            raise HTTPException(403, str(e))
        caller_lvl = int((caller or {}).get("access_level", 5))
        actor_label = caller_device_id or "macOS_WebUI"

    from pathlib import Path
    import re
    from ..core import team_auth

    safe_name = Path(file.filename or "uploaded.db").name
    if not safe_name or safe_name in {".", ".."}:
        raise HTTPException(400, "Invalid filename.")

    safe_folder = re.sub(r"[^a-zA-Z0-9_\-\u00C0-\u1EF9 ]+", "", (folder or "").strip()).strip() or "Mac_Default"
    tstore = team_auth.get_team_store()
    folder_lvl = tstore.get_folder_access_level(safe_folder)
    if caller_lvl < folder_lvl:
        raise HTTPException(403, f"Tài khoản cấp L{caller_lvl} không được tải tài liệu lên thư mục '{safe_folder}' (yêu cầu L{folder_lvl}).")
    uploads_dir = macos_controller._UPLOADS_DIR
    target_dir = (uploads_dir / safe_folder).resolve()
    if not target_dir.is_relative_to(uploads_dir.resolve()):
        raise HTTPException(400, "Invalid folder path.")
    target_dir.mkdir(parents=True, exist_ok=True)

    dest = (target_dir / safe_name).resolve()
    if not dest.is_relative_to(uploads_dir.resolve()):
        raise HTTPException(400, "Path traversal rejected.")

    content = await file.read()

    # Zero-Trust Pre-Upload Security Gate: scan document content before writing to DB Vault / FTS5
    from .orchestrator_routes import _extract_file_text
    from ..core import zerotrust_orchestrator as zt_orch

    extracted_text = _extract_file_text(safe_name, content)
    scan_res = zt_orch.scan_and_sanitize(
        f"DB Vault Upload: {safe_name}",
        inline_documents=[{"name": safe_name, "content": extracted_text}],
    )
    if scan_res["blocked"]:
        zt_orch.get_orchestrator_store().append_audit(
            event_type="DB_UPLOAD_BLOCKED",
            actor=caller_device_id or "macOS_WebUI",
            latency_ms=scan_res["latency_ms"],
            payload={"filename": safe_name, "folder": safe_folder, "reasons": scan_res["blocked_reasons"]},
        )
        raise HTTPException(
            403,
            detail={
                "error": "Zero-Trust Pre-Upload Gate BLOCKED this document.",
                "filename": safe_name,
                "blocked_reasons": scan_res["blocked_reasons"],
                "stages": scan_res["stages"],
            },
        )

    dest.write_bytes(content)
    res = macos_controller.register_uploaded_db(dest)
    from ..core import hybrid_rag

    inferred_lvl = access_level
    if inferred_lvl is None:
        m_lvl = re.search(r"role_l([1-5])", (tag or "").lower())
        inferred_lvl = int(m_lvl.group(1)) if m_lvl else folder_lvl
    inferred_lvl = max(1, min(5, int(inferred_lvl)))
    if caller_lvl < inferred_lvl:
        inferred_lvl = caller_lvl
    tstore.upsert_vault_folder(
        folder_name=safe_folder,
        role_id=(tag or f"role_l{inferred_lvl}"),
        access_level=inferred_lvl,
        created_by=actor_label,
    )

    rag_info = hybrid_rag.get_hybrid_rag().index_document(
        doc_name=safe_name,
        folder=safe_folder,
        text=extracted_text,
        tenant_id=tenant_id or "default",
        access_level=inferred_lvl,
    )
    res["folder"] = safe_folder
    res["tag"] = (tag or "").strip()
    res["hybrid_rag"] = rag_info
    res["security_scan"] = {
        "status": "VERIFIED",
        "latency_ms": scan_res["latency_ms"],
        "stages": scan_res["stages"],
    }
    zt_orch.get_orchestrator_store().append_audit(
        event_type="DB_UPLOAD_VERIFIED",
        actor=caller_device_id or "macOS_WebUI",
        latency_ms=scan_res["latency_ms"],
        payload={"filename": safe_name, "folder": safe_folder},
    )
    return res


@router.get("/macos/uploads")
async def macos_list_uploads(request: Request):
    from ..core import team_auth

    caller = auth_context.current_device.get() or {}
    caller_lvl = int(caller.get("access_level", 5 if caller.get("is_admin", True) else 1))
    tstore = team_auth.get_team_store()
    uploads_dir = macos_controller._UPLOADS_DIR
    if not uploads_dir.exists():
        return {"folders": [], "caller_access_level": caller_lvl}
    folders = []
    for entry in sorted(uploads_dir.iterdir()):
        if entry.is_dir() and not entry.name.startswith("."):
            # Never expose private per-user Chat_Attachments folder in shared Database Vault listing
            if entry.name == "Chat_Attachments":
                continue
            flvl = tstore.get_folder_access_level(entry.name)
            if flvl > caller_lvl:
                continue
            files = [
                {
                    "name": f.name,
                    "size": f.stat().st_size,
                    "mtime": f.stat().st_mtime,
                    "folder": entry.name,
                    "access_level": flvl,
                    "path": str(f),
                }
                for f in sorted(entry.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True)
                if f.is_file() and not f.name.startswith(".")
            ]
            folders.append({"name": entry.name, "access_level": flvl, "files": files})
    return {"folders": folders, "caller_access_level": caller_lvl}


@router.get("/macos/uploads/download")
async def macos_download_upload(
    request: Request,
    folder: str,
    filename: str,
    caller_device_id: str | None = None,
):
    from pathlib import Path
    from fastapi.responses import FileResponse
    from ..core import team_auth

    st = request.app.state
    caller = auth_context.current_device.get()
    if caller and caller.get("zone") == "team_session":
        caller_lvl = int(caller.get("access_level", 1))
    else:
        try:
            macos_controller.verify_macos_control_permission(st.db, _caller_ip(request), caller_device_id)
        except PermissionError as e:
            raise HTTPException(403, str(e))
        caller_lvl = int((caller or {}).get("access_level", 5))

    safe_folder = Path(folder).name
    if safe_folder == "Chat_Attachments":
        raise HTTPException(403, "Tệp đính kèm chat riêng tư không được phép tải qua Vault chung.")
    flvl = team_auth.get_team_store().get_folder_access_level(safe_folder)
    if caller_lvl < flvl:
        raise HTTPException(403, f"Từ chối truy cập: tài khoản cấp L{caller_lvl} không được tải tệp trong '{safe_folder}' (yêu cầu L{flvl}).")

    uploads_root = macos_controller._UPLOADS_DIR.resolve()
    target = (uploads_root / safe_folder / Path(filename).name).resolve()
    if not target.is_relative_to(uploads_root) or not target.is_file():
        raise HTTPException(404, "File not found in Database Vault.")
    return FileResponse(path=str(target), filename=target.name)


@router.delete("/macos/uploads")
async def macos_delete_upload(
    request: Request,
    folder: str,
    filename: str,
    tenant_id: str = "default",
):
    """Synchronized Right-to-Delete: removes file from disk AND purges its FTS5 + bge-m3 vectors."""
    from pathlib import Path
    from ..core import hybrid_rag, zerotrust_orchestrator as zt_orch

    caller = auth_context.current_device.get() or {}
    if not (caller.get("is_owner") or caller.get("is_manager") or caller.get("is_admin")):
        raise HTTPException(403, "Chỉ Quản lý hoặc Giám đốc (Manager/Owner) mới được xóa tài liệu khỏi Database Vault.")

    safe_folder = Path(folder).name
    safe_name = Path(filename).name
    uploads_root = macos_controller._UPLOADS_DIR.resolve()
    target = (uploads_root / safe_folder / safe_name).resolve()
    if not target.is_relative_to(uploads_root):
        raise HTTPException(400, "Invalid path.")
    disk_deleted = False
    if target.is_file():
        target.unlink()
        disk_deleted = True

    rag_del = hybrid_rag.get_hybrid_rag().delete_document(
        doc_name=safe_name, folder=safe_folder, tenant_id=tenant_id or "default"
    )
    zt_orch.get_orchestrator_store().append_audit(
        event_type="DB_FILE_DELETED",
        actor=caller.get("username") or caller.get("display_name") or "owner",
        latency_ms=0.0,
        payload={"folder": safe_folder, "filename": safe_name, "disk_deleted": disk_deleted, "rag_chunks_deleted": rag_del["chunks_deleted"]},
    )
    return {"ok": True, "folder": safe_folder, "filename": safe_name, "disk_deleted": disk_deleted, "hybrid_rag": rag_del}


@router.get("/macos/screen/stream")
async def macos_screen_stream(
    request: Request,
    caller_device_id: str | None = None,
    width: int = 1080,
    fps: int = 30,
    quality: float = 0.52,
):
    try:
        macos_controller.verify_fast_screen_permission(
            client_ip=_caller_ip(request), caller_device_id=caller_device_id
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    w, h = macos_screen.get_display_size()
    trusted = macos_screen.is_accessibility_trusted()
    return StreamingResponse(
        macos_screen.stream_mjpeg_30fps(max_width=width, fps=fps, quality=quality),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={
            "Cache-Control": "no-store, no-transform",
            "X-Accel-Buffering": "no",
            "X-Screen-Width": str(w),
            "X-Screen-Height": str(h),
            "X-Accessibility-Trusted": "true" if trusted else "false",
        },
    )


@router.get("/macos/screen/frame")
async def macos_screen_frame(
    request: Request,
    caller_device_id: str | None = None,
    width: int = 1120,
    quality: int = 52,
):
    st = request.app.state
    try:
        macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=caller_device_id
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    try:
        data, w, h, trusted = await macos_screen.capture_screen_jpeg(max_width=width, quality=quality)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(503, str(e))
    return Response(
        content=data,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "no-store",
            "X-Screen-Width": str(w),
            "X-Screen-Height": str(h),
            "X-Accessibility-Trusted": "true" if trusted else "false",
        },
    )


class MacOSScreenInputReq(BaseModel):
    type: str = Field(..., min_length=1)
    nx: float = 0.5
    ny: float = 0.5
    end_nx: float | None = None
    end_ny: float | None = None
    dx: float = 0.0
    dy: float = 0.0
    text: str | None = None
    key: str | None = None
    caller_device_id: str | None = None


@router.post("/macos/screen/input")
async def macos_screen_input(request: Request, body: MacOSScreenInputReq):
    try:
        macos_controller.verify_fast_screen_permission(
            client_ip=_caller_ip(request), caller_device_id=body.caller_device_id
        )
        return await macos_screen.inject_input(body.model_dump())
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))



# ---------- H10. Shared Long-Term Personal Memory (Admin Only) ----------
@router.get("/memory")
async def list_personal_memory(request: Request, caller_device_id: str | None = None):
    st = request.app.state
    try:
        macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=caller_device_id
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    return {"items": memory_store.list_memories(st.db)}


class MemoryCreateReq(BaseModel):
    content: str = Field(..., min_length=1, max_length=800)
    category: str = "fact"
    pinned: bool = False
    caller_device_id: str | None = None


@router.post("/memory", status_code=201)
async def create_personal_memory(request: Request, body: MemoryCreateReq):
    st = request.app.state
    try:
        macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=body.caller_device_id
        )
        return memory_store.add_memory(st.db, body.content, category=body.category, source="explicit", pinned=body.pinned)
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))



@router.delete("/memory/{memory_id}")
async def delete_personal_memory(request: Request, memory_id: str, caller_device_id: str | None = None):
    st = request.app.state
    try:
        macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=caller_device_id
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    if not memory_store.delete_memory(st.db, memory_id):
        raise HTTPException(404, "Memory item not found")
    return {"deleted": True, "id": memory_id}


# ---------- H10b. Two-Way Antigravity Remote Control Bridge (Admin Only) ----------
@router.get("/antigravity/status")
async def antigravity_remote_status(request: Request, caller_device_id: str | None = None):
    st = request.app.state
    try:
        macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=caller_device_id
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    return await antigravity_bridge.get_status(st.db)


class AntigravityActionReq(BaseModel):
    action: str = Field(..., min_length=1)
    params: dict = Field(default_factory=dict)
    caller_device_id: str | None = None


@router.post("/antigravity/action")
async def antigravity_remote_action(request: Request, body: AntigravityActionReq):
    st = request.app.state
    try:
        caller = macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=body.caller_device_id
        )
        if body.action in ("dispatch", "send", "create", "delete", "rename", "archive"):
            gate = risk_gate.evaluate_gate(
                st.db,
                action="delete_file" if body.action == "delete" else "antigravity_action",
                params={"bridge_action": body.action, "bridge_params": body.params},
                raw_text=str(body.params.get("prompt") or body.params.get("title") or body.action),
                source="antigravity_api",
                created_by=caller["display_name"],
            )
            if not gate["allowed"]:
                status = await antigravity_bridge.get_status(st.db)
                return {
                    "approval_required": True,
                    "pending_approval": gate["approval"],
                    "output": f"🔐 Face ID required on iPhone 16 Pro Max: {gate['approval']['title']}",
                    "bridge_status": status,
                }
        res = await antigravity_bridge.execute_action(
            st.db, legacy_api.handoffs, action=body.action, params=body.params
        )
        status = await antigravity_bridge.get_status(st.db)
        return {**res, "bridge_status": status}
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))

    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, str(e))


# ---------- H10c. Zero-Trust Risk Gate & Face ID Antigravity Session Pass (Admin Only) ----------
@router.get("/macos/risk/status")
async def macos_risk_status(request: Request, caller_device_id: str | None = None):
    st = request.app.state
    try:
        macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=caller_device_id
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    return risk_gate.list_approvals(st.db)


class RiskApproveReq(BaseModel):
    approval_id: str = Field(..., min_length=4)
    nonce: str = Field(..., min_length=8)
    grant_session: bool = False
    caller_device_id: str | None = None
    signature_b64: str = Field(..., min_length=20)


@router.post("/macos/risk/approve")
async def macos_risk_approve(request: Request, body: RiskApproveReq):
    st = request.app.state
    try:
        return await macos_controller.execute_approved_risk_action(
            st.db,
            st.ollama,
            st.models,
            legacy_api.handoffs,
            approval_id=body.approval_id,
            nonce=body.nonce,
            grant_session=body.grant_session,
            client_ip=_caller_ip(request),
            caller_device_id=body.caller_device_id,
            signature_b64=body.signature_b64,
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))



class RiskDenyReq(BaseModel):
    approval_id: str = Field(..., min_length=4)
    caller_device_id: str | None = None


@router.post("/macos/risk/deny")
async def macos_risk_deny(request: Request, body: RiskDenyReq):
    st = request.app.state
    try:
        caller = macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=body.caller_device_id
        )
        denied = risk_gate.deny_approval(st.db, body.approval_id, actor=caller["display_name"])
        return {"denied": True, "approval": denied, "risk_status": risk_gate.list_approvals(st.db)}
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))



class RiskGrantPassReq(BaseModel):
    ttl_hours: float = Field(1.0, ge=0.25, le=4.0)
    nonce: str = Field(..., min_length=8)
    signature_b64: str = Field(..., min_length=20)
    caller_device_id: str | None = None


@router.post("/macos/risk/grant-pass")
async def macos_risk_grant_pass(request: Request, body: RiskGrantPassReq):
    from ..core import device_auth

    st = request.app.state
    try:
        caller = macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=body.caller_device_id
        )
        device_auth.verify_signed_challenge(
            st.db,
            device_id=caller["id"],
            nonce=body.nonce,
            scope="grant_antigravity_pass",
            target_id="antigravity_pass",
            signature_b64=body.signature_b64,
        )
        pass_info = risk_gate.grant_antigravity_pass(
            st.db, granted_by=caller["display_name"], ttl_seconds=body.ttl_hours * 3600.0
        )
        return {"granted": True, "antigravity_pass": pass_info, "risk_status": risk_gate.list_approvals(st.db)}
    except PermissionError as e:
        raise HTTPException(403, str(e))


class RiskRevokePassReq(BaseModel):
    caller_device_id: str | None = None


@router.post("/macos/risk/revoke-pass")
async def macos_risk_revoke_pass(request: Request, body: RiskRevokePassReq | None = None):
    st = request.app.state
    cid = body.caller_device_id if body else None
    try:
        caller = macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=cid
        )
        pass_info = risk_gate.revoke_antigravity_pass(st.db, actor=caller["display_name"])
        return {"revoked": True, "antigravity_pass": pass_info, "risk_status": risk_gate.list_approvals(st.db)}
    except PermissionError as e:
        raise HTTPException(403, str(e))


@router.post("/macos/panic-lock")
async def macos_panic_lock(request: Request, body: RiskRevokePassReq | None = None):
    st = request.app.state
    cid = body.caller_device_id if body else None
    try:
        vision_agent.request_abort(actor="Panic Lock")
        return await macos_controller.panic_lock_mac(
            st.db, st.ollama, client_ip=_caller_ip(request), caller_device_id=cid
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))


# ---------- H10d. Active 10-Block Memory (bge-m3 Semantic + Compaction) ----------
@router.get("/memory/blocks")
async def memory_ten_blocks(request: Request, caller_device_id: str | None = None):
    st = request.app.state
    try:
        macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=caller_device_id
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    return memory_store.get_ten_block_snapshot(st.db)


@router.post("/memory/compact")
async def memory_compact(request: Request, body: RiskRevokePassReq | None = None):
    st = request.app.state
    cid = body.caller_device_id if body else None
    try:
        macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=cid
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    synced = await memory_store.sync_missing_embeddings(st.db, st.ollama)
    comp = memory_store.compact_memories(st.db)
    return {**comp, "synced_vectors": synced, "snapshot": memory_store.get_ten_block_snapshot(st.db)}


class MemorySearchReq(BaseModel):
    query: str = Field(..., min_length=1, max_length=400)
    limit: int = Field(8, ge=1, le=20)
    caller_device_id: str | None = None


@router.post("/memory/search")
async def memory_semantic_search(request: Request, body: MemorySearchReq):
    st = request.app.state
    try:
        macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=body.caller_device_id
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    items = await memory_store.semantic_search_memories(st.db, st.ollama, body.query, limit=body.limit)
    return {"query": body.query, "embedding_model": memory_store.EMBED_MODEL, "items": items}


# ---------- H10e. Closed-Loop Vision + Accessibility Agent ----------
@router.get("/macos/vision-agent/status")
async def macos_vision_status(request: Request, caller_device_id: str | None = None):
    st = request.app.state
    try:
        macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=caller_device_id
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    return vision_agent.get_status()


class VisionGoalReq(BaseModel):
    goal: str = Field(..., min_length=2, max_length=1200)
    target_app: str | None = None
    max_steps: int = Field(6, ge=1, le=8)
    caller_device_id: str | None = None


@router.post("/macos/vision-agent/run")
async def macos_vision_run(request: Request, body: VisionGoalReq):
    st = request.app.state
    try:
        caller = macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=body.caller_device_id
        )
        return await vision_agent.run_goal(
            st.db,
            st.ollama,
            st.models,
            goal=body.goal,
            target_app=body.target_app,
            max_steps=body.max_steps,
            actor=caller["display_name"],
        )
    except risk_gate.RiskApprovalRequired as req_err:
        return {
            "running": False,
            "status": "approval_required",
            "approval_required": True,
            "pending_approval": req_err.approval,
        }
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))



@router.post("/macos/vision-agent/stop")
async def macos_vision_stop(request: Request, body: RiskRevokePassReq | None = None):
    st = request.app.state
    cid = body.caller_device_id if body else None
    try:
        caller = macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=cid
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    return vision_agent.request_abort(actor=caller["display_name"])


@router.get("/macos/ax-inspect")
async def macos_ax_inspect(request: Request, app: str | None = None, caller_device_id: str | None = None):
    st = request.app.state
    try:
        macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=caller_device_id
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    return await vision_agent.inspect_ax_tree(app)


# ---------- H10f. Proactive Background Missions & Companion SSE Stream ----------
@router.get("/missions/status")
async def missions_status(request: Request, caller_device_id: str | None = None):
    st = request.app.state
    try:
        macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=caller_device_id
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    return {
        **mission_scheduler.list_missions_status(st.db),
        "vision_agent": vision_agent.get_status(),
    }


@router.post("/missions/{mission_id}/run")
async def missions_run_now(request: Request, mission_id: str, body: RiskRevokePassReq | None = None):
    st = request.app.state
    cid = body.caller_device_id if body else None
    try:
        caller = macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=cid
        )
        run_res = await mission_scheduler.run_mission(st.db, st.ollama, st.models, mission_id, actor=caller["display_name"])
        return {**run_res, **mission_scheduler.list_missions_status(st.db)}
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(404, str(e))


class MissionToggleReq(BaseModel):
    enabled: bool
    caller_device_id: str | None = None


@router.post("/missions/{mission_id}/toggle")
async def missions_toggle(request: Request, mission_id: str, body: MissionToggleReq):
    st = request.app.state
    try:
        macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=body.caller_device_id
        )
        return mission_scheduler.toggle_mission(st.db, mission_id, body.enabled)
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(404, str(e))


@router.get("/companion/events")
async def companion_sse_stream(request: Request, caller_device_id: str | None = None):
    try:
        macos_controller.verify_fast_screen_permission(
            client_ip=_caller_ip(request), caller_device_id=caller_device_id
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    return StreamingResponse(
        companion_events.stream_sse(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.get("/models/router-preview")
async def router_preview(request: Request, prompt: str = "", has_image: bool = False):
    return request.app.state.models.route_detailed(prompt, "auto", has_image=has_image)


class WebResearchReq(BaseModel):
    query: str = Field(..., min_length=2, max_length=600)
    source: Literal["all", "google", "x", "facebook"] = "all"
    use_vision_if_gated: bool = False
    browser_app: str = "Safari"
    caller_device_id: str | None = None


@router.post("/research/web")
async def research_web_endpoint(request: Request, body: WebResearchReq):
    st = request.app.state
    try:
        caller = macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=body.caller_device_id
        )
        return await web_research.search_and_synthesize(
            st.db,
            st.ollama,
            st.models,
            query=body.query,
            source=body.source,
            use_vision_if_gated=body.use_vision_if_gated,
            browser_app=body.browser_app,
            actor=caller["display_name"],
        )
    except risk_gate.RiskApprovalRequired as req_err:
        return {
            "mode": "approval_required",
            "approval_required": True,
            "pending_approval": req_err.approval,
            "summary": f"🔐 Face ID required on iPhone 16 Pro Max: {req_err.approval['title']}",
            "results": [],
        }
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))



# ---------- H11. Approval-Gated Connectors (Google Workspace: Gmail + Calendar + Browser) ----------
@router.get("/connectors/status")
async def connectors_status(request: Request, caller_device_id: str | None = None):
    st = request.app.state
    try:
        macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=caller_device_id
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    return connectors.get_connectors_status(st.db)


class GoogleConfigReq(BaseModel):
    client_id: str = Field(..., min_length=5)
    client_secret: str = Field(..., min_length=5)
    caller_device_id: str | None = None


@router.post("/connectors/google/config")
async def connectors_google_config(request: Request, body: GoogleConfigReq):
    st = request.app.state
    try:
        macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=body.caller_device_id
        )
        connectors.save_google_config(st.db, body.client_id, body.client_secret)
        auth_url = connectors.build_google_auth_url(st.db)
        return {"saved": True, "auth_url": auth_url, **connectors.get_connectors_status(st.db)}
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))



@router.get("/connectors/google/auth-url")
async def connectors_google_auth_url(request: Request, caller_device_id: str | None = None):
    st = request.app.state
    try:
        macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=caller_device_id
        )
        return {"auth_url": connectors.build_google_auth_url(st.db)}
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))



@router.get("/connectors/google/callback")
async def connectors_google_callback(request: Request, code: str | None = None, error: str | None = None):
    if error:
        return HTMLResponse(f"<html><body style='background:#0f0d0c;color:#f88;font-family:monospace;padding:32px'><h2>Google OAuth Cancelled</h2><p>{error}</p></body></html>", status_code=400)
    if not code:
        return HTMLResponse("<html><body style='background:#0f0d0c;color:#f88;font-family:monospace;padding:32px'><h2>Missing authorization code</h2></body></html>", status_code=400)
    try:
        tokens = await connectors.exchange_google_code(request.app.state.db, code)
        email = tokens.get("email") or "Google Account"
        return HTMLResponse(
            f"<html><body style='background:#0f0d0c;color:#b6e878;font-family:monospace;padding:40px;text-align:center'>"
            f"<h2>✔ Google Workspace Connected</h2>"
            f"<p style='color:#eee'>Signed in as <b>{email}</b> (Gmail + Google Calendar enabled with iPhone Approval Gate).</p>"
            f"<p style='color:#999'>You can close this tab and return to AI Workroom.</p>"
            f"<script>setTimeout(()=>window.close(),2200)</script></body></html>"
        )
    except Exception as e:  # noqa: BLE001
        return HTMLResponse(f"<html><body style='background:#0f0d0c;color:#f88;font-family:monospace;padding:32px'><h2>OAuth Exchange Failed</h2><p>{e}</p></body></html>", status_code=400)


@router.post("/connectors/google/disconnect")
async def connectors_google_disconnect(request: Request, caller_device_id: str | None = None):
    st = request.app.state
    try:
        macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=caller_device_id
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    connectors.disconnect_google(st.db)
    return connectors.get_connectors_status(st.db)


class ConnectorReadReq(BaseModel):
    connector: Literal["gmail", "gcal", "browser"]
    query: str = ""
    url: str = ""
    days: int = 7
    caller_device_id: str | None = None


@router.post("/connectors/read")
async def connectors_read(request: Request, body: ConnectorReadReq):
    st = request.app.state
    try:
        macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=body.caller_device_id
        )
        if body.connector == "gmail":
            txt = await connectors.read_gmail_inbox(st.db, query=body.query or "in:inbox", max_results=6)
        elif body.connector == "gcal":
            txt = await connectors.read_google_calendar(st.db, days=body.days)
        else:
            txt = await connectors.read_browser_url(body.url or body.query)
        return {"ok": True, "connector": body.connector, "output": txt}
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))



class ConnectorDraftReq(BaseModel):
    connector: Literal["gmail", "gcal", "browser"]
    action: Literal["send_email", "create_event", "open_url"]
    title: str = ""
    payload: dict = Field(default_factory=dict)
    caller_device_id: str | None = None


@router.post("/connectors/draft", status_code=201)
async def connectors_draft(request: Request, body: ConnectorDraftReq):
    st = request.app.state
    try:
        caller = macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=body.caller_device_id
        )
        p = body.payload
        if body.action == "send_email":
            title = body.title or f"Send Email → {p.get('to', '(recipient)')}"
            summary = f"Subject: {p.get('subject', '')}\nBody: {str(p.get('body', ''))[:240]}"
        elif body.action == "create_event":
            title = body.title or f"Calendar Event: {p.get('summary', 'New Event')}"
            summary = f"Start: {p.get('start', '')}\nEnd: {p.get('end', '')}\nLocation: {p.get('location', '')}"
        else:
            title = body.title or f"Open URL: {p.get('url', '')}"
            summary = f"URL: {p.get('url', '')}"
        draft = connectors.create_approval_draft(
            st.db, body.connector, body.action, title, summary, p, created_by=caller["display_name"]
        )
        return {"draft": draft, **connectors.get_connectors_status(st.db)}
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))



class ApprovalDecisionReq(BaseModel):
    payload: dict | None = None
    caller_device_id: str | None = None


@router.post("/approvals/{approval_id}/approve")
async def approve_connector_action(request: Request, approval_id: str, body: ApprovalDecisionReq | None = None):
    st = request.app.state
    cid = body.caller_device_id if body else None
    try:
        caller = macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=cid
        )
        res = await connectors.approve_and_execute(
            st.db, approval_id, actor=caller["display_name"], edited_payload=(body.payload if body else None)
        )
        return {**res, **connectors.get_connectors_status(st.db)}
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))



@router.post("/approvals/{approval_id}/reject")
async def reject_connector_action(request: Request, approval_id: str, body: ApprovalDecisionReq | None = None):
    st = request.app.state
    cid = body.caller_device_id if body else None
    try:
        caller = macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=cid
        )
        res = connectors.reject_approval(st.db, approval_id, actor=caller["display_name"])
        return {**res, **connectors.get_connectors_status(st.db)}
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


@router.post("/research/web/stream")
async def research_web_stream_endpoint(request: Request, body: WebResearchReq):
    st = request.app.state
    try:
        caller = macos_controller.verify_macos_control_permission(
            st.db, client_ip=_caller_ip(request), caller_device_id=body.caller_device_id
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))

    async def gen():
        async for ev in web_research.stream_search_and_synthesize(
            st.db,
            st.ollama,
            st.models,
            query=body.query,
            source=body.source,
            actor=caller["display_name"],
        ):
            etype = ev.get("type", "event")
            yield f"event: {etype}\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


class VoiceTTSReq(BaseModel):
    text: str = Field(..., min_length=1, max_length=600)
    lang: Literal["vi", "en", "auto"] = "auto"
    caller_device_id: str | None = None


@router.post("/voice/tts")
async def voice_neural_tts(request: Request, body: VoiceTTSReq):
    """Official Neural Female TTS (`vi-VN-HoaiMyNeural` / `en-US-JennyNeural`) with native macOS `Linh` offline fallback."""
    try:
        macos_controller.verify_fast_screen_permission(
            client_ip=_caller_ip(request), caller_device_id=body.caller_device_id
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))

    spoken = web_research._build_spoken_summary(body.text, max_chars=195)
    if not spoken:
        raise HTTPException(400, "No speakable text.")

    import re as _re
    import tempfile as _tempfile

    has_vn = bool(_re.search(r"[ăâđêôơưàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]", spoken, _re.I))
    use_vi = (body.lang == "vi") or (body.lang == "auto" and has_vn)
    voice_name = "vi-VN-HoaiMyNeural" if use_vi else "en-US-JennyNeural"
    rate = "+16%" if use_vi else "+10%"

    # 1. Primary: Official Microsoft Neural Female Voice (`vi-VN-HoaiMyNeural`)
    try:
        import edge_tts

        comm = edge_tts.Communicate(spoken, voice_name, rate=rate)
        audio_buf = bytearray()

        async def _collect():
            async for chunk in comm.stream():
                if chunk.get("type") == "audio":
                    audio_buf.extend(chunk["data"])

        await asyncio.wait_for(_collect(), timeout=6.5)
        if audio_buf:
            return Response(
                content=bytes(audio_buf),
                media_type="audio/mpeg",
                headers={"Cache-Control": "no-store", "X-TTS-Engine": voice_name},
            )
    except Exception:  # noqa: BLE001
        pass

    # 2. Native Official Apple macOS Voice (`Linh` vi_VN / `Samantha` en_US) -> sub-0.2s zero-cloud AAC m4a
    mac_voice = "Linh" if use_vi else "Samantha"
    try:
        with _tempfile.NamedTemporaryFile(suffix=".m4a", delete=True) as tmp:
            proc = await asyncio.create_subprocess_exec(
                "/usr/bin/say", "-v", mac_voice, "-r", "208", "-o", tmp.name, spoken
            )
            await asyncio.wait_for(proc.communicate(), timeout=5.0)
            data = Path(tmp.name).read_bytes()
            if data:
                return Response(
                    content=data,
                    media_type="audio/mp4",
                    headers={"Cache-Control": "no-store", "X-TTS-Engine": f"macos-{mac_voice}"},
                )
    except Exception as e:  # noqa: BLE001
        raise HTTPException(503, f"Neural TTS unavailable: {e}")
    raise HTTPException(503, "Neural TTS unavailable")


# ---------- H12. Workstation App Live Project & Progress Auto-Sync ----------
@router.get("/workstation/sync")
async def workstation_live_sync(request: Request, caller_device_id: str | None = None):
    st = request.app.state
    try:
        macos_controller.verify_fast_screen_permission(
            client_ip=_caller_ip(request), caller_device_id=caller_device_id
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    return await workstation_sync.build_sync_snapshot(st.db, st.ollama)


class WorkstationTaskUpdateReq(BaseModel):
    task_id: str = Field(..., min_length=4)
    status: str | None = None
    progress: int | None = Field(None, ge=0, le=100)
    notes: str | None = None
    caller_device_id: str | None = None


@router.post("/workstation/task-update")
async def workstation_task_update(request: Request, body: WorkstationTaskUpdateReq):
    st = request.app.state
    try:
        macos_controller.verify_fast_screen_permission(
            client_ip=_caller_ip(request), caller_device_id=body.caller_device_id
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    return workstation_sync.record_workstation_override(
        st.db, body.task_id, status=body.status, progress=body.progress, notes=body.notes
    )
