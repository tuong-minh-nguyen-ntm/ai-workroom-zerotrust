"""Two-way Remote Bridge between AI Workroom (iPhone / Web) and Google Antigravity Desktop on macOS.
Uses Antigravity's official local Connect HTTP+JSON `product.v1.ConversationService` API + transcript reader + MCP handoff."""
import asyncio
import json
import os
import time
import uuid
from pathlib import Path
import httpx

BRAIN_DIR = Path.home() / ".gemini" / "antigravity" / "brain"


def get_ls_credentials(db) -> tuple[str, str, str]:
    """Returns (ls_address, csrf_token, project_id) from current environment or persisted DB config."""
    env_addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    env_csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    env_proj = os.environ.get("ANTIGRAVITY_PROJECT_ID", "").strip()

    saved = db.get_setting("antigravity.ls_config", {}) or {}
    if env_addr and env_csrf:
        cfg = {
            "ls_address": env_addr,
            "csrf_token": env_csrf,
            "project_id": env_proj or saved.get("project_id", ""),
        }
        if cfg != saved:
            db.set_setting("antigravity.ls_config", cfg)
        return cfg["ls_address"], cfg["csrf_token"], cfg["project_id"]

    return (
        str(saved.get("ls_address", "")),
        str(saved.get("csrf_token", "")),
        str(saved.get("project_id", "")),
    )


async def _call_conv_service(db, method: str, payload: dict, timeout: float = 8.0) -> dict:
    addr, csrf, _ = get_ls_credentials(db)
    if not addr or not csrf:
        raise RuntimeError("Antigravity Language Server credentials not initialized. Ensure Antigravity Desktop is open on MacBook Pro.")
    url = f"http://{addr}/product.v1.ConversationService/{method}"
    headers = {
        "Content-Type": "application/json",
        "Connect-Protocol-Version": "1",
        "x-antigravity-csrf-token": csrf,
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code != 200:
            raise RuntimeError(f"Antigravity {method} HTTP {resp.status_code}: {resp.text[:240]}")
        return resp.json()


def _format_conv(c: dict) -> dict:
    ann = c.get("annotations") or {}
    st = c.get("state") or {}
    meta = c.get("metadata") or {}
    title = (ann.get("title") or st.get("summary") or "Untitled Antigravity Task").strip()
    return {
        "id": c.get("id", ""),
        "title": title,
        "summary": st.get("summary") or "",
        "run_state": st.get("runState") or "RUN_STATE_IDLE",
        "updated_at": st.get("updateTime") or meta.get("createTime") or "",
        "pinned": bool(ann.get("pinned")),
        "starred": bool(ann.get("starred")),
        "archived": bool(ann.get("archived")),
        "tags": ann.get("tags") or meta.get("tags") or [],
    }


def read_conversation_output(conversation_id: str, max_turns: int = 4) -> str:
    """Reads the latest visible assistant responses from Antigravity's local transcript logs."""
    cid = (conversation_id or "").strip()
    if not cid or "/" in cid or ".." in cid:
        return ""
    log_dir = BRAIN_DIR / cid / ".system_generated" / "logs"
    full_path = log_dir / "transcript_full.jsonl"
    compact_path = log_dir / "transcript.jsonl"
    target = full_path if full_path.is_file() else compact_path
    if not target.is_file():
        return ""

    entries: list[str] = []
    try:
        lines = target.read_text("utf-8", errors="replace").splitlines()
        for raw in lines[-60:]:
            raw = raw.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
            except Exception:  # noqa: BLE001
                continue
            etype = obj.get("type", "")
            content = str(obj.get("content") or "").strip()
            if etype == "PLANNER_RESPONSE" and content:
                entries.append(content)
    except Exception:  # noqa: BLE001
        return ""

    if not entries:
        return ""
    return "\n\n---\n\n".join(entries[-max_turns:])


async def get_status(db) -> dict:
    addr, _, proj = get_ls_credentials(db)
    try:
        data = await _call_conv_service(db, "ListConversations", {"pageSize": 20, "includeArchived": False}, timeout=4.0)
        convs = [_format_conv(c) for c in (data.get("conversations") or [])]
        running_count = sum(1 for c in convs if c["run_state"] == "RUN_STATE_RUNNING")
        return {
            "connected": True,
            "ls_address": addr,
            "project_id": proj,
            "running_count": running_count,
            "conversations": convs,
        }
    except Exception as e:  # noqa: BLE001
        return {
            "connected": False,
            "ls_address": addr or "offline",
            "project_id": proj,
            "running_count": 0,
            "conversations": [],
            "error": str(e),
        }


async def dispatch_command(
    db,
    handoffs_store: dict,
    prompt: str,
    model: str = "flash",
    wait_for_completion: bool = True,
    timeout_seconds: float = 80.0,
    bring_to_front: bool = False,
) -> dict:
    """Creates a real Antigravity conversation and executes the user's command remotely."""
    clean_prompt = prompt.strip()
    if not clean_prompt:
        raise ValueError("Prompt cannot be empty.")

    if bring_to_front:
        await asyncio.create_subprocess_exec("/usr/bin/open", "-a", "Antigravity")

    _, _, proj_id = get_ls_credentials(db)
    task_id = str(uuid.uuid4())
    handoffs_store[task_id] = {
        "taskId": task_id,
        "provider": "antigravity-desktop",
        "prompt": clean_prompt,
        "status": "pending",
        "createdAt": time.time(),
    }

    valid_model = model if model in ("flash_lite", "flash", "pro") else "flash"
    short_title = "📱 " + (clean_prompt.splitlines()[0][:52] if clean_prompt else "Remote Task")
    wrapped_prompt = (
        f"{clean_prompt}\n\n"
        f"[AI Workroom Remote Task — taskId=\"{task_id}\": Execute this request autonomously. "
        f"When finished, call the `workroom_deliver_response` MCP tool (server `agentic-os-local`) once with "
        f"taskId=\"{task_id}\" and `response` set to your concise final answer for the user's iPhone.]"
    )

    req_body: dict = {
        "title": short_title,
        "model": valid_model,
        "tags": ["workroom-remote"],
        "prompt": [{"text": wrapped_prompt}],
    }
    if proj_id:
        req_body["projectId"] = proj_id

    created = await _call_conv_service(db, "CreateConversation", req_body, timeout=12.0)
    conv = created.get("conversation") or {}
    conv_id = conv.get("id", "")

    if not wait_for_completion:
        return {
            "ok": True,
            "conversation_id": conv_id,
            "task_id": task_id,
            "status": "running",
            "output": f"🚀 Launched Antigravity Agent in background (Conversation `{conv_id[:8]}` · model `{valid_model}`). Tap 'Read Output' anytime to check progress.",
        }

    deadline = time.monotonic() + timeout_seconds
    saw_running = False
    while time.monotonic() < deadline:
        await asyncio.sleep(1.2)
        # 1. Check if MCP tool `workroom_deliver_response` already delivered the response
        ho = handoffs_store.get(task_id)
        if ho and ho.get("status") == "complete" and ho.get("response"):
            return {
                "ok": True,
                "conversation_id": conv_id,
                "task_id": task_id,
                "status": "complete",
                "output": str(ho["response"]),
            }

        # 2. Check Antigravity ConversationService runState + transcript log
        if conv_id:
            try:
                c_state = await _call_conv_service(db, "GetConversation", {"conversationId": conv_id}, timeout=4.0)
                rstate = (c_state.get("state") or {}).get("runState", "")
                if rstate == "RUN_STATE_RUNNING":
                    saw_running = True
                elif rstate == "RUN_STATE_IDLE":
                    txt = read_conversation_output(conv_id, max_turns=1)
                    if txt:
                        return {
                            "ok": True,
                            "conversation_id": conv_id,
                            "task_id": task_id,
                            "status": "complete",
                            "output": txt,
                        }
                    if saw_running:
                        await asyncio.sleep(0.6)
                        txt2 = read_conversation_output(conv_id, max_turns=1)
                        if txt2:
                            return {
                                "ok": True,
                                "conversation_id": conv_id,
                                "task_id": task_id,
                                "status": "complete",
                                "output": txt2,
                            }
            except Exception:  # noqa: BLE001
                pass

    partial = read_conversation_output(conv_id, max_turns=1) if conv_id else ""
    return {
        "ok": True,
        "conversation_id": conv_id,
        "task_id": task_id,
        "status": "running",
        "output": partial
        or f"⏳ Antigravity Agent is still working on this task (Conversation `{conv_id[:8]}`). Open ☰ → 🌌 Antigravity Control to view live progress and read the final output when complete.",
    }


async def execute_action(db, handoffs_store: dict, action: str, params: dict) -> dict:
    if action == "open_app":
        await asyncio.create_subprocess_exec("/usr/bin/open", "-a", "Antigravity")
        return {"ok": True, "output": "✔ Brought Antigravity Desktop to the front on MacBook Pro."}

    if action == "dispatch":
        prompt = str(params.get("prompt", "")).strip()
        model = str(params.get("model", "flash")).strip()
        wait = bool(params.get("wait", True))
        front = bool(params.get("bring_to_front", False))
        return await dispatch_command(
            db,
            handoffs_store,
            prompt=prompt,
            model=model,
            wait_for_completion=wait,
            timeout_seconds=75.0,
            bring_to_front=front,
        )

    if action == "read_output":
        cid = str(params.get("conversation_id", "")).strip()
        if not cid:
            raise ValueError("Missing conversation_id.")
        c_info = await _call_conv_service(db, "GetConversation", {"conversationId": cid}, timeout=4.0)
        fmt = _format_conv(c_info)
        txt = read_conversation_output(cid, max_turns=3)
        header = f"[{fmt['title']} · {fmt['run_state'].replace('RUN_STATE_', '')}]"
        return {
            "ok": True,
            "conversation_id": cid,
            "title": fmt["title"],
            "run_state": fmt["run_state"],
            "output": f"{header}\n\n{txt or '(No visible response output yet — agent may still be thinking or running tools.)'}",
        }

    if action == "pin":
        cid = str(params.get("conversation_id", "")).strip()
        pinned = bool(params.get("pinned", True))
        await _call_conv_service(db, "UpdateConversation", {"conversationId": cid, "annotations": {"pinned": pinned}})
        return {"ok": True, "output": f"✔ {'Pinned' if pinned else 'Unpinned'} conversation."}

    if action == "archive":
        cid = str(params.get("conversation_id", "")).strip()
        await _call_conv_service(db, "UpdateConversation", {"conversationId": cid, "annotations": {"archived": True}})
        return {"ok": True, "output": "✔ Archived Antigravity conversation."}

    raise ValueError(f"Unsupported Antigravity action: {action}")
