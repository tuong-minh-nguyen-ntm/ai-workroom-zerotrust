"""Legacy Workroom endpoints, ported 1:1 from server.mjs so the existing HTML/JS works unchanged.
Ollama, Gemini, and Codex calls all go through the shared single-question FIFO GenerationQueue."""
import asyncio
import json
import os
import re
import subprocess
import time
import uuid
from pathlib import Path

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse

from ..config import FRONTEND_DIR, settings
from ..core import antigravity_bridge, auth_context, connectors, macos_controller, memory_store, risk_gate, tailscale_manager, team_auth, web_research
from ..core.model_manager import EMBED_HINT
from ..providers.ollama_provider import ProviderError

router = APIRouter(prefix="/api")
HANDOFF_TTL_S = 6 * 3600
handoffs: dict[str, dict] = {}
_codex_state = FRONTEND_DIR / ".codex-state"
GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"

# Verified working Gemini models that reliably connect and answer on the configured Google AI Studio key
VERIFIED_GEMINI_MODELS = [
    {"name": "gemini-3.5-flash-lite", "displayName": "Gemini 3.5 Flash Lite"},
    {"name": "gemini-3.1-flash-lite", "displayName": "Gemini 3.1 Flash Lite"},
    {"name": "gemini-3-flash-preview", "displayName": "Gemini 3 Flash Preview"},
    {"name": "gemini-3.1-flash-lite-preview", "displayName": "Gemini 3.1 Flash Lite Preview"},
    {"name": "gemini-flash-lite-latest", "displayName": "Gemini Flash-Lite Latest"},
]
VERIFIED_GEMINI_IDS = [m["name"] for m in VERIFIED_GEMINI_MODELS]


def err(status: int, msg: str) -> JSONResponse:
    return JSONResponse({"error": msg}, status_code=status)


async def body_json(req: Request) -> dict:
    raw = await req.body()
    if len(raw) > 1024 * 1024:
        raise ProviderError("Request too large", 413)
    try:
        return json.loads(raw or b"{}")
    except ValueError:
        raise ProviderError("Invalid JSON", 400)


_GEM_CACHE = {"ts": -1e9, "val": ""}


def gemini_key() -> str:
    """Env var or macOS Keychain (AgenticOS.GoogleAIStudio / workroom). Cached 5m, never returned to clients."""
    import time as _t

    k = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if k:
        return k
    if _t.monotonic() - _GEM_CACHE["ts"] < 300:
        return _GEM_CACHE["val"]
    for cmd in (
        ["/usr/bin/security", "find-generic-password", "-s", "AgenticOS.GoogleAIStudio", "-a", "workroom", "-w"],
        ["/usr/bin/swift", str(FRONTEND_DIR / "keychain-gemini-read.swift")],
    ):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout.strip()
            if out:
                _GEM_CACHE.update(ts=_t.monotonic(), val=out)
                return out
        except Exception:  # noqa: BLE001
            continue
    _GEM_CACHE.update(ts=_t.monotonic(), val="")
    return ""


async def gemini_key_async() -> str:
    """Non-blocking version for async handlers."""
    return await asyncio.to_thread(gemini_key)


async def cli_status(bin_: str, args: list[str], timeout: float = 2.5) -> dict:
    try:
        p = await asyncio.create_subprocess_exec(
            bin_, *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL
        )
    except OSError:
        return {"installed": False, "ready": False, "detail": "CLI is not installed"}
    try:
        out, _ = await asyncio.wait_for(p.communicate(), timeout)
    except asyncio.TimeoutError:
        p.terminate()
        return {"installed": True, "ready": False, "detail": "CLI is installed, but login/readiness could not be confirmed"}
    line = out.decode().strip().split("\n")[0]
    ok = p.returncode == 0
    return {
        "installed": True,
        "ready": ok,
        "detail": line or ("CLI is responding" if ok else "CLI is installed, but login may be required"),
    }


def mcp_configured(file: Path) -> dict:
    try:
        args = json.loads(file.read_text())["mcpServers"]["agentic-os-local"].get("args", [])
        return {"configured": str(FRONTEND_DIR / "mcp-server.mjs") in args}
    except Exception:  # noqa: BLE001
        return {"configured": False}


@router.get("/health")
async def health(request: Request):
    from ..providers import splash as splash_provider

    st = request.app.state
    sp = await splash_provider.health()
    try:
        all_models = [m["name"] for m in await st.ollama.list_models() if not EMBED_HINT.search(m["name"])]
        order = {"qwen2.5vl:7b": 0, "qwen3:14b": 1}
        all_models.sort(key=lambda n: (order.get(n, 99), n))
        splash_ids = [f"splash:{m}" for m in (sp.get("models") or [settings.splash_default_model])]
        all_models = splash_ids + [m for m in all_models if m not in splash_ids]
        local = {"connected": True, "models": all_models, "detail": "Ollama + Splash ready (via FastAPI)"}
    except ProviderError as e:
        splash_ids = [f"splash:{m}" for m in (sp.get("models") or [settings.splash_default_model])] if sp.get("connected") else []
        local = {"connected": bool(splash_ids), "models": splash_ids, "detail": str(e)}
    codex = await cli_status(settings.codex_bin, ["login", "status"])
    home = Path.home()
    claude = mcp_configured(home / "Library/Application Support/Claude/claude_desktop_config.json")
    agy = mcp_configured(home / ".gemini/config/mcp_config.json")
    has_key = bool(gemini_key())
    return {
        "ollama": local,
        "splash": sp,
        "codexCli": codex["installed"],
        "codex": codex,
        "claudeDesktop": "deep-link-prefill",
        "antigravityDesktop": "open-and-copy",
        "geminiApi": {
            "configured": has_key,
            "detail": "Key is stored in macOS Keychain" if has_key else "API key is not configured",
        },
        "mcp": {
            "configured": claude["configured"] or agy["configured"],
            "tools": ["ollama_list_models", "ollama_chat", "codex_read_only_review", "workroom_deliver_response"],
            "clients": {"claudeDesktop": claude, "antigravity": agy},
        },
        "safety": "Codex performs read-only reviews only; file changes, desktop actions, sending, and publishing require user approval.",
        "backend": "fastapi",
    }


@router.get("/news")
async def news():
    async with httpx.AsyncClient(timeout=8) as c:
        r = await c.get("https://hacker-news.firebaseio.com/v0/topstories.json")
        if r.status_code != 200:
            return err(502, f"Hacker News HTTP {r.status_code}")
        ids = r.json()[:40]

        async def item(i):
            try:
                q = await c.get(f"https://hacker-news.firebaseio.com/v0/item/{i}.json", timeout=5)
                return q.json() if q.status_code == 200 else None
            except Exception:  # noqa: BLE001
                return None

        items = await asyncio.gather(*(item(i) for i in ids))
    ai = re.compile(
        r"\b(ai|artificial intelligence|llm|gpt|claude|gemini|agent|ollama|open.?source model|machine learning)\b", re.I
    )
    stories = [x for x in items if x and x.get("type") == "story" and x.get("title") and ai.search(x["title"])][:20]
    return {
        "source": "Hacker News",
        "fetchedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "stories": [
            {
                "id": s["id"],
                "title": s["title"],
                "url": s.get("url") or f"https://news.ycombinator.com/item?id={s['id']}",
                "score": s.get("score"),
                "by": s.get("by"),
                "time": s.get("time"),
                "comments": s.get("descendants", 0),
            }
            for s in stories
        ],
    }


async def gemini_models() -> list[dict]:
    key = gemini_key()
    if not key:
        raise ProviderError("Google AI Studio key is not saved in macOS Keychain.", 400)
    return list(VERIFIED_GEMINI_MODELS)


async def gemini_chat(
    model: str,
    prompt: str,
    *,
    thinking_level: str = "balanced",
    images: list[dict] | None = None,
) -> str:
    key = gemini_key()
    if not key:
        raise ProviderError("Google AI Studio key is not saved in macOS Keychain.", 400)
    requested = model if model in VERIFIED_GEMINI_IDS else VERIFIED_GEMINI_IDS[0]
    candidates = [requested] + [m for m in VERIFIED_GEMINI_IDS if m != requested]
    last_err = "Gemini API request failed."

    parts_in: list[dict] = [{"text": prompt}]
    for img in (images or [])[:4]:
        b64 = str(img.get("data") or "").strip()
        mime = str(img.get("mime_type") or "image/png").strip()
        if b64:
            if "," in b64 and b64.startswith("data:"):
                b64 = b64.split(",", 1)[1]
            parts_in.append({"inline_data": {"mime_type": mime, "data": b64}})

    tl = (thinking_level or "medium").strip().lower()
    budget_map = {
        "low": 0, "fast": 0,
        "medium": 1024, "balanced": 1024,
        "high": 4096, "deep": 4096,
        "xhigh": 8192, "extra high": 8192,
    }
    gen_cfg = {"thinkingConfig": {"thinkingBudget": budget_map.get(tl, 1024)}} if tl in budget_map else None

    async with httpx.AsyncClient(timeout=60) as c:
        for cand in candidates:
            base_body: dict = {"contents": [{"parts": parts_in}]}
            if gen_cfg:
                base_body["generationConfig"] = gen_cfg
            grounded_body = {**base_body, "tools": [{"google_search": {}}]}
            plain_no_think = {"contents": [{"parts": parts_in}]}
            # Prefer live Google Search Grounding; gracefully fall back if model rejects tools or thinkingConfig
            for payload in (grounded_body, base_body, plain_no_think):
                try:
                    r_gc = await c.post(
                        f"{GEMINI_BASE}/models/{cand}:generateContent",
                        headers={"x-goog-api-key": key},
                        json=payload,
                    )
                    if r_gc.status_code == 200:
                        d_gc = r_gc.json()
                        parts = d_gc.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                        txt = "\n".join(p.get("text", "") for p in parts if p.get("text")).strip()
                        if txt:
                            return txt
                    else:
                        d_err = r_gc.json() if r_gc.content else {}
                        last_err = d_err.get("error", {}).get("message") or f"Gemini API HTTP {r_gc.status_code}"
                except Exception as e:  # noqa: BLE001
                    last_err = str(e)
    raise ProviderError(last_err)


async def _fallback_llm_answer(app_state, system_prefix: str, prompt: str) -> str:
    full_prompt = f"{system_prefix}\n\nUser request:\n{prompt}"
    try:
        return await gemini_chat(VERIFIED_GEMINI_IDS[0], full_prompt)
    except Exception:  # noqa: BLE001
        if app_state is not None and hasattr(app_state, "models") and hasattr(app_state, "ollama"):
            model, _ = app_state.models.route(prompt, "")
            await app_state.models.ensure(model)
            app_state.models.acquire(model)
            try:
                base_opts: dict = {"max_tokens": settings.default_max_output_tokens}
                if "deepseek-r1" not in model:
                    base_opts["think"] = False
                opts = app_state.models.options_for(model, base_opts)
                return await app_state.ollama.chat(model, [{"role": "user", "content": full_prompt}], opts)
            finally:
                app_state.models.release(model)
        raise


async def codex_review(prompt: str, app_state=None) -> str:
    _codex_state.mkdir(exist_ok=True)
    env = {**os.environ, "NO_COLOR": "1", "CODEX_SQLITE_HOME": str(_codex_state)}
    msg = (
        "Answer the following request as Codex (GPT-6 Astra · Codex Mode). You are running in read-only mode: "
        "do not modify files, run write commands, or send data externally. Provide clear code, technical analysis, "
        "or step-by-step solutions.\n\n"
        + prompt
    )
    try:
        p = await asyncio.create_subprocess_exec(
            settings.codex_bin,
            "exec",
            "--ignore-user-config",
            "--sandbox",
            "read-only",
            "--skip-git-repo-check",
            "--ephemeral",
            "-",
            cwd=FRONTEND_DIR,
            env=env,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out, errb = await asyncio.wait_for(p.communicate(msg.encode()), 45)
        if p.returncode == 0 and out.decode().strip():
            return out.decode()[:300000].strip()
    except Exception:  # noqa: BLE001
        errb = b""
    # Fallback seamlessly when OpenAI Codex CLI hits usage limit or is offline
    try:
        return await _fallback_llm_answer(
            app_state,
            "You are Codex (GPT-6 Astra · Codex mode), a specialized code & technical reasoning agent. Answer concisely and accurately.",
            prompt,
        )
    except Exception as e:  # noqa: BLE001
        raw_err = errb.decode()[-30000:].strip() if errb else str(e)
        raise ProviderError(raw_err or "Codex request failed.")


@router.get("/gemini/models")
async def gemini_models_ep():
    return {"models": await gemini_models()}


def _caller_status(req: Request, d: dict | None = None) -> dict:
    ctx_caller = auth_context.current_device.get()
    if ctx_caller and ctx_caller.get("zone") == "team_session":
        return ctx_caller
    ip = (req.client.host if req.client else "127.0.0.1") or "127.0.0.1"
    sim = (d or {}).get("caller_device_id") or req.headers.get("x-caller-device-id")
    st = tailscale_manager.get_status(req.app.state.db, client_ip=ip, simulated_device_id=sim)["caller"]
    st.setdefault("is_owner", bool(st.get("is_admin")))
    st.setdefault("can_use_antigravity", bool(st.get("is_admin")))
    st.setdefault("access_level", 5 if st.get("is_admin") else 1)
    return st


@router.post("/desktop/handoffs", status_code=201)
async def create_handoff(req: Request):
    d = await body_json(req)
    caller = _caller_status(req, d)
    if caller.get("blocked"):
        return err(403, "Your account has been temporarily suspended by an Administrator.")
    if not caller.get("is_admin"):
        return err(403, "This system is restricted to Administrators. Users may only use Gemini and Local AI.")
    provider, prompt = str(d.get("provider", "")), str(d.get("prompt", "")).strip()
    if provider not in ("claude-desktop", "antigravity-desktop"):
        return err(400, "Only Claude Desktop and Antigravity Desktop are supported.")
    if not prompt or len(prompt) > 12000:
        return err(400, "Prompt must be between 1 and 12,000 characters.")
    now = time.time()
    for k in [k for k, t in handoffs.items() if now - t["createdAt"] > HANDOFF_TTL_S]:
        handoffs.pop(k)
    tid = str(uuid.uuid4())
    handoffs[tid] = {"taskId": tid, "provider": provider, "prompt": prompt, "status": "pending", "createdAt": now}
    return {"taskId": tid}


@router.get("/desktop/handoffs/{task_id}")
async def get_handoff(task_id: str):
    t = handoffs.get(task_id)
    if not t:
        return err(404, "Handoff session does not exist or has expired.")
    return {
        "taskId": task_id,
        "provider": t["provider"],
        "status": t["status"],
        "response": t.get("response"),
        "completedAt": t.get("completedAt"),
    }


@router.post("/desktop/response")
async def deliver_response(req: Request):
    d = await body_json(req)
    t = handoffs.get(str(d.get("taskId", "")))
    resp = str(d.get("response", "")).strip()
    if not t:
        return err(404, "No Workroom session is waiting for a response.")
    if t["status"] == "complete":
        return err(409, "Workroom has already received a response for this session.")
    if not resp or len(resp) > 300000:
        return err(400, "Response must be between 1 and 300,000 characters.")
    t.update(response=resp, status="complete", completedAt=int(time.time() * 1000))
    return {"received": True, "taskId": t["taskId"], "provider": t["provider"]}


@router.post("/desktop/open-antigravity")
async def open_antigravity():
    await asyncio.create_subprocess_exec("/usr/bin/open", "-a", "Antigravity")
    return {"opened": True, "app": "Antigravity Desktop"}


def _strip_untrusted_blocks(text: str) -> str:
    """Strip RAG <untrusted_data> blocks before intent parsing so vault snippets never trigger macOS/FaceID gates."""
    s = re.sub(r"<untrusted_data\b[^>]*>.*?</untrusted_data>", "", text or "", flags=re.IGNORECASE | re.DOTALL)
    s = re.sub(r"Tài liệu liên quan trích từ Database Vault[\s\S]*$", "", s, flags=re.IGNORECASE)
    return s.strip()


@router.post("/run")
async def run(req: Request):
    d = await body_json(req)
    caller = _caller_status(req, d)
    if caller.get("blocked"):
        return err(403, "Your account has been temporarily suspended by an Administrator.")
    prompt = str(d.get("prompt", "")).strip()
    if not prompt:
        return err(400, "Enter a request first.")
    if len(prompt) > settings.max_prompt_chars:
        return err(413, "Request cannot exceed 12,000 characters.")
    provider = d.get("provider")
    allowed_providers = ("ollama", "gemini", "antigravity-desktop", "antigravity") if caller.get("can_use_antigravity") else ("ollama", "gemini")
    if not caller.get("is_owner") and provider not in allowed_providers:
        return err(403, "Tài khoản này không được phép dùng nhà cung cấp này. Chỉ dùng Local AI / Gemini (hoặc Antigravity khi được cấp quyền).")
    thinking_level = str(d.get("thinking_level") or "balanced").strip().lower()
    raw_images = d.get("images") if isinstance(d.get("images"), list) else []
    images_clean = [
        {"mime_type": str(im.get("mime_type") or "image/png"), "data": str(im.get("data") or "")}
        for im in raw_images[:4]
        if isinstance(im, dict) and im.get("data")
    ]
    user_label = caller.get("display_name") or "Local"
    t0_run = time.perf_counter()

    # Physical macOS host automation & personal owner memory are STRICTLY isolated to `is_owner`!
    auto_logs: list[str] = []
    memory_notes: list[str] = []
    connector_reads: list[str] = []
    connector_drafts: list[str] = []
    memory_ctx = ""
    if caller.get("is_owner"):
        try:
            memory_notes = memory_store.extract_and_store_from_prompt(req.app.state.db, prompt)
            memory_ctx = await asyncio.wait_for(
                memory_store.build_semantic_memory_context(req.app.state.db, req.app.state.ollama, prompt, limit=8),
                timeout=3.5,
            )
        except Exception:  # noqa: BLE001
            try:
                memory_ctx = memory_store.build_memory_context(req.app.state.db, prompt, limit=8)
            except Exception:  # noqa: BLE001
                pass
        clean_intent_prompt = _strip_untrusted_blocks(prompt)
        try:
            connector_reads, connector_drafts = await connectors.handle_natural_connector_intent(req.app.state.db, clean_intent_prompt)
        except Exception:  # noqa: BLE001
            pass
        for act, prm in macos_controller.parse_natural_macos_intent(clean_intent_prompt):
            try:
                res = await macos_controller._execute_primitive(
                    req.app.state.db,
                    req.app.state.ollama,
                    req.app.state.models,
                    act,
                    prm,
                    risk_source="workspace_run",
                    risk_actor=user_label,
                    raw_text=prompt,
                )
                auto_logs.append(res)
            except risk_gate.RiskApprovalRequired as req_err:
                ap = req_err.approval
                return {
                    "text": (
                        f"🔐 [Face ID Security Gate · {ap['risk_level'].upper()}]\n"
                        f"{ap['title']}\n\n{ap['summary']}\n\n"
                        "⏳ Please confirm with Face ID on your iPhone 16 Pro Max (90s one-time nonce)."
                    ),
                    "provider": provider,
                    "reviewRequired": True,
                    "approvalRequired": True,
                    "pendingApproval": ap,
                }
            except Exception as e:  # noqa: BLE001
                auto_logs.append(f"⚠ {act}: {e}")

    effective_prompt = prompt
    try:
        from ..core import dynamic_extensions
        ext_match = dynamic_extensions.match_extensions_for_prompt(prompt)
        if ext_match.get("injected_context"):
            effective_prompt = f"{ext_match['injected_context']}\n\n{effective_prompt}"
    except Exception:  # noqa: BLE001
        pass
    if memory_ctx:
        effective_prompt = f"{memory_ctx}\n\nUser request:\n{effective_prompt}"
    if connector_reads:
        effective_prompt = (
            f"{effective_prompt}\n\n[Live Google Workspace / Browser Read Context]\n"
            + "\n\n".join(connector_reads)
        )
    if connector_drafts:
        effective_prompt = (
            f"{effective_prompt}\n\n[Approval Gate Notice: The following draft(s) were created and sent to the user's iPhone for approval before execution: "
            + "; ".join(connector_drafts)
            + ". Confirm clearly that the draft is waiting for approval in ☰ → Connectors & Approvals.]"
        )
    if auto_logs:
        effective_prompt = (
            f"{effective_prompt}\n\n[System Note: You HAVE full macOS file & system permissions. The following actions were ALREADY executed on MacBook Pro M4 Pro: {'; '.join(auto_logs)}. Confirm the completed action concisely in the user's language.]"
        )

    from ..providers import splash as splash_provider

    if provider == "splash" or (provider == "ollama" and splash_provider.is_splash_model(str(d.get("model") or ""))):
        req_model = str(d.get("model") or settings.splash_default_model)
        async with req.app.state.queue.slot(prompt=prompt, provider="splash", model=req_model, user=user_label):
            sp_res = await splash_provider.chat(
                req_model,
                [{"role": "user", "content": effective_prompt}],
                thinking_level=thinking_level,
                max_tokens=settings.default_max_output_tokens,
            )
            text = sp_res["text"]
    elif provider == "ollama":
        should_search, search_src = web_research.detect_web_search_intent(prompt)
        if should_search and not auto_logs:
            async with req.app.state.queue.slot(prompt=prompt, provider="ollama", model=web_research.SEARCH_MODEL, user=user_label):
                res_web = await web_research.search_and_synthesize(
                    req.app.state.db,
                    req.app.state.ollama,
                    req.app.state.models,
                    query=prompt,
                    source=search_src,
                    use_vision_if_gated=False,
                    actor=user_label,
                )
                text = f"🔎 [Web & Social Research · {res_web['model']} · {search_src.upper()}]\n\n{res_web['summary']}"
        else:
            model, _ = req.app.state.models.route(prompt, str(d.get("model") or ""))
            async with req.app.state.queue.slot(prompt=prompt, provider="ollama", model=model, user=user_label):
                await req.app.state.models.ensure(model)
                req.app.state.models.acquire(model)
                try:
                    base_opts: dict = {"max_tokens": settings.default_max_output_tokens}
                    if "deepseek-r1" not in model:
                        base_opts["think"] = thinking_level in ("high", "xhigh", "extra high", "deep")
                    opts = req.app.state.models.options_for(model, base_opts)
                    user_msg: dict = {"role": "user", "content": effective_prompt}
                    if images_clean:
                        user_msg["images"] = [
                            im["data"].split(",", 1)[1] if im["data"].startswith("data:") and "," in im["data"] else im["data"]
                            for im in images_clean
                        ]
                    text = await req.app.state.ollama.chat(model, [user_msg], opts)
                finally:
                    req.app.state.models.release(model)
    elif provider == "gemini":
        gmodel = str(d.get("model") or "")
        async with req.app.state.queue.slot(prompt=prompt, provider="gemini", model=gmodel, user=user_label):
            text = await gemini_chat(gmodel, effective_prompt, thinking_level=thinking_level, images=images_clean)
    elif provider == "codex":
        async with req.app.state.queue.slot(prompt=prompt, provider="codex", model="codex-cli", user=user_label):
            text = await codex_review(effective_prompt, req.app.state)
    elif provider in ("antigravity-desktop", "antigravity"):
        ag_model = str(d.get("model") or "flash")
        gate = risk_gate.evaluate_gate(
            req.app.state.db,
            action="antigravity_bridge",
            params={"prompt": effective_prompt, "model": ag_model},
            raw_text=prompt,
            source="workspace_run",
            created_by=user_label,
        )
        if not gate["allowed"]:
            ap = gate["approval"]
            return {
                "text": (
                    f"🔐 [Face ID Security Gate · {ap['risk_level'].upper()}]\n"
                    f"{ap['title']}\n\n{ap['summary']}\n\n"
                    "⏳ Please confirm with Face ID on your iPhone 16 Pro Max (90s one-time nonce)."
                ),
                "provider": provider,
                "reviewRequired": True,
                "approvalRequired": True,
                "pendingApproval": ap,
            }
        ag_queue = getattr(req.app.state, "antigravity_queue", req.app.state.queue)
        async with ag_queue.slot(prompt=prompt, provider="antigravity-desktop", model=ag_model, user=user_label):
            try:
                ag_res = await antigravity_bridge.dispatch_command(
                    req.app.state.db,
                    handoffs,
                    prompt=effective_prompt,
                    model=ag_model,
                    wait_for_completion=True,
                    timeout_seconds=80.0,
                )
                text = ag_res["output"]
            except Exception:  # noqa: BLE001
                text = await _fallback_llm_answer(
                    req.app.state,
                    "You are Antigravity (Floating ring · error checking & verification agent). Inspect the request carefully, identify edge cases or errors, and provide a verified answer.",
                    effective_prompt,
                )
    elif provider in ("claude-desktop", "claude"):
        async with req.app.state.queue.slot(prompt=prompt, provider="claude-desktop", model="claude", user=user_label):
            text = await _fallback_llm_answer(
                req.app.state,
                "You are Claude (Neural network · planning & architecture agent). Structure your answer with clear reasoning and actionable steps.",
                effective_prompt,
            )
    elif provider == "multi":
        async with req.app.state.queue.slot(prompt=prompt, provider="multi", model="multi-agent", user=user_label):
            step1 = await _fallback_llm_answer(
                req.app.state,
                "You are Step 1 (Planning & Codex Analysis) in a Multi-Agent workflow. Provide a concise analysis and plan for the request.",
                effective_prompt,
            )
            step2 = await _fallback_llm_answer(
                req.app.state,
                "You are Step 2 (Antigravity Verification & Final Synthesis) in a Multi-Agent workflow. Review the previous step and produce the final verified response.",
                f"{effective_prompt}\n\n--- Step 1 Output ---\n{step1}",
            )
            text = f"Codex & Planning:\n{step1}\n\nAntigravity Synthesis:\n{step2}"
    else:
        return err(400, "Unsupported provider. Claude Desktop and Antigravity Desktop use app handoff mode.")

    prefix_blocks: list[str] = []
    if auto_logs:
        prefix_blocks.append("🤖 [macOS File & System Automation Executed]\n" + "\n".join(auto_logs))
    if connector_drafts:
        prefix_blocks.append("🔐 [Approval-Gated Connector Draft Created]\n" + "\n".join(connector_drafts))
    if memory_notes:
        prefix_blocks.append("🧠 [Shared Long-Term Memory Updated]\n" + "\n".join(f"• {n}" for n in memory_notes))
    if prefix_blocks:
        text = "\n\n".join(prefix_blocks) + "\n\n" + text
    return {"text": text, "provider": provider, "reviewRequired": True}


async def _gemini_stream(model: str, prompt: str):
    key = gemini_key()
    if not key:
        raise ProviderError("Google AI Studio key is not saved in macOS Keychain.", 400)
    requested = model if model in VERIFIED_GEMINI_IDS else VERIFIED_GEMINI_IDS[0]
    url = f"{GEMINI_BASE}/models/{requested}:streamGenerateContent?alt=sse"
    yielded = False
    try:
        async with httpx.AsyncClient(timeout=60) as c:
            async with c.stream(
                "POST",
                url,
                headers={"x-goog-api-key": key},
                json={"contents": [{"parts": [{"text": prompt}]}]},
            ) as r:
                if r.status_code == 200:
                    async for line in r.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        if not raw or raw == "[DONE]":
                            continue
                        try:
                            d = json.loads(raw)
                            parts = d.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                            for p in parts:
                                t = p.get("text")
                                if t:
                                    yielded = True
                                    yield t
                        except Exception:  # noqa: BLE001
                            continue
    except Exception:  # noqa: BLE001
        pass
    if not yielded:
        full = await gemini_chat(requested, prompt)
        yield full


@router.post("/run/stream")
async def run_stream(req: Request):
    """Real-time token-by-token SSE streaming version of /api/run so characters appear instantaneously on iPhone."""
    d = await body_json(req)
    caller = _caller_status(req, d)
    if caller.get("blocked"):
        return err(403, "Your account has been temporarily suspended by an Administrator.")
    prompt = str(d.get("prompt", "")).strip()
    if not prompt:
        return err(400, "Enter a request first.")
    if len(prompt) > settings.max_prompt_chars:
        return err(413, "Request cannot exceed 12,000 characters.")
    provider = d.get("provider")
    allowed_providers = ("ollama", "gemini", "antigravity-desktop", "antigravity") if caller.get("can_use_antigravity") else ("ollama", "gemini")
    if not caller.get("is_owner") and provider not in allowed_providers:
        return err(403, "Tài khoản này không được phép dùng nhà cung cấp này.")
    user_label = caller.get("display_name") or "Local"

    def _sse(event: str, payload: dict) -> str:
        return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"

    async def gen():
        t0_stream = time.perf_counter()
        auto_logs: list[str] = []
        memory_notes: list[str] = []
        connector_reads: list[str] = []
        connector_drafts: list[str] = []
        memory_ctx = ""

        if caller.get("is_owner"):
            try:
                memory_notes = memory_store.extract_and_store_from_prompt(req.app.state.db, prompt)
                memory_ctx = await asyncio.wait_for(
                    memory_store.build_semantic_memory_context(req.app.state.db, req.app.state.ollama, prompt, limit=8),
                    timeout=3.0,
                )
            except Exception:  # noqa: BLE001
                try:
                    memory_ctx = memory_store.build_memory_context(req.app.state.db, prompt, limit=8)
                except Exception:  # noqa: BLE001
                    pass
            clean_intent_prompt = _strip_untrusted_blocks(prompt)
            try:
                connector_reads, connector_drafts = await connectors.handle_natural_connector_intent(req.app.state.db, clean_intent_prompt)
            except Exception:  # noqa: BLE001
                pass
            for act, prm in macos_controller.parse_natural_macos_intent(clean_intent_prompt):
                try:
                    res = await macos_controller._execute_primitive(
                        req.app.state.db,
                        req.app.state.ollama,
                        req.app.state.models,
                        act,
                        prm,
                        risk_source="workspace_run",
                        risk_actor=user_label,
                        raw_text=prompt,
                    )
                    auto_logs.append(res)
                except risk_gate.RiskApprovalRequired as req_err:
                    ap = req_err.approval
                    msg = (
                        f"🔐 [Face ID Security Gate · {ap['risk_level'].upper()}]\n"
                        f"{ap['title']}\n\n{ap['summary']}\n\n"
                        "⏳ Vui lòng xác nhận Face ID trên iPhone 16 Pro Max."
                    )
                    yield _sse("approval", {"pendingApproval": ap, "text": msg})
                    yield _sse("done", {"text": msg, "spoken_summary": "Lệnh này cần xác thực Face ID trên iPhone.", "ok": True})
                    return
                except Exception as e:  # noqa: BLE001
                    auto_logs.append(f"⚠ {act}: {e}")

        effective_prompt = prompt
        if memory_ctx:
            effective_prompt = f"{memory_ctx}\n\nUser request:\n{effective_prompt}"
        if connector_reads:
            effective_prompt += "\n\n[Live Google Workspace / Browser Read Context]\n" + "\n\n".join(connector_reads)
        if connector_drafts:
            effective_prompt += "\n\n[Approval Gate Notice: Draft created for iPhone approval: " + "; ".join(connector_drafts) + "]"
        if auto_logs:
            effective_prompt += (
                f"\n\n[System Note: The following actions were ALREADY executed on MacBook Pro M4 Pro: {'; '.join(auto_logs)}. "
                "Confirm concisely in the user's language.]"
            )

        prefix_blocks: list[str] = []
        if auto_logs:
            prefix_blocks.append("🤖 [macOS Automation]\n" + "\n".join(auto_logs))
        if connector_drafts:
            prefix_blocks.append("🔐 [Approval Draft]\n" + "\n".join(connector_drafts))
        if memory_notes:
            prefix_blocks.append("🧠 [Memory Updated]\n" + "\n".join(f"• {n}" for n in memory_notes))

        acc: list[str] = []
        if prefix_blocks:
            pref = "\n\n".join(prefix_blocks) + "\n\n"
            acc.append(pref)
            yield _sse("delta", {"text": pref})

        try:
            from ..providers import splash as splash_provider

            req_model_stream = str(d.get("model") or "")
            thinking_level_stream = str(d.get("thinkingLevel") or d.get("thinking_level") or "medium").strip().lower()
            if provider == "splash" or (provider == "ollama" and splash_provider.is_splash_model(req_model_stream)):
                sp_model = req_model_stream or settings.splash_default_model
                yield _sse("meta", {"model": sp_model, "provider": "splash", "thinking_level": thinking_level_stream})
                async with req.app.state.queue.slot(prompt=prompt, provider="splash", model=sp_model, user=user_label):
                    async for ch in splash_provider.stream_chat(
                        sp_model,
                        [{"role": "user", "content": effective_prompt}],
                        thinking_level=thinking_level_stream,
                        max_tokens=settings.default_max_output_tokens,
                    ):
                        txt = ch.get("text")
                        if txt:
                            acc.append(txt)
                            yield _sse("delta", {"text": txt})
            elif provider == "ollama":
                should_search, search_src = web_research.detect_web_search_intent(prompt)
                if should_search and not auto_logs:
                    async with req.app.state.queue.slot(prompt=prompt, provider="ollama", model=web_research.SEARCH_MODEL, user=user_label):
                        async for ev in web_research.stream_search_and_synthesize(
                            req.app.state.db,
                            req.app.state.ollama,
                            req.app.state.models,
                            query=prompt,
                            source=search_src,
                            actor=user_label,
                        ):
                            et = ev.get("type")
                            if et == "delta":
                                acc.append(ev["text"])
                                yield _sse("delta", {"text": ev["text"]})
                            elif et == "sources":
                                yield _sse("sources", {"sources": ev.get("sources", [])})
                            elif et == "done":
                                full_txt = "".join(acc).strip() or ev.get("summary", "")
                                yield _sse("done", {"text": full_txt, "spoken_summary": ev.get("spoken_summary", ""), "ok": True})
                                return
                else:
                    model, reason = req.app.state.models.route(prompt, str(d.get("model") or ""))
                    yield _sse("meta", {"model": model, "reason": reason})
                    async with req.app.state.queue.slot(prompt=prompt, provider="ollama", model=model, user=user_label):
                        await req.app.state.models.ensure(model)
                        req.app.state.models.acquire(model)
                        try:
                            base_opts: dict = {"max_tokens": settings.default_max_output_tokens}
                            if "deepseek-r1" not in model:
                                base_opts["think"] = False
                            opts = req.app.state.models.options_for(model, base_opts)
                            async for ch in req.app.state.ollama.stream_chat(
                                model, [{"role": "user", "content": effective_prompt}], opts
                            ):
                                txt = ch.get("text")
                                if txt:
                                    acc.append(txt)
                                    yield _sse("delta", {"text": txt})
                        finally:
                            req.app.state.models.release(model)
            elif provider == "gemini":
                gmodel = str(d.get("model") or "")
                yield _sse("meta", {"model": gmodel or VERIFIED_GEMINI_IDS[0]})
                async with req.app.state.queue.slot(prompt=prompt, provider="gemini", model=gmodel, user=user_label):
                    async for tok in _gemini_stream(gmodel, effective_prompt):
                        acc.append(tok)
                        yield _sse("delta", {"text": tok})
            elif provider == "codex":
                async with req.app.state.queue.slot(prompt=prompt, provider="codex", model="codex-cli", user=user_label):
                    res = await codex_review(effective_prompt, req.app.state)
                    acc.append(res)
                    yield _sse("delta", {"text": res})
            elif provider in ("antigravity-desktop", "antigravity"):
                ag_model = str(d.get("model") or "flash")
                gate = risk_gate.evaluate_gate(
                    req.app.state.db,
                    action="antigravity_bridge",
                    params={"prompt": effective_prompt, "model": ag_model},
                    raw_text=prompt,
                    source="workspace_run",
                    created_by=user_label,
                )
                if not gate["allowed"]:
                    ap = gate["approval"]
                    msg = f"🔐 [Face ID Security Gate]\n{ap['title']}\n\n{ap['summary']}"
                    yield _sse("approval", {"pendingApproval": ap, "text": msg})
                    yield _sse("done", {"text": msg, "spoken_summary": "Lệnh Antigravity cần xác nhận Face ID.", "ok": True})
                    return
                ag_queue = getattr(req.app.state, "antigravity_queue", req.app.state.queue)
                async with ag_queue.slot(prompt=prompt, provider="antigravity-desktop", model=ag_model, user=user_label):
                    try:
                        ag_res = await antigravity_bridge.dispatch_command(
                            req.app.state.db, handoffs, prompt=effective_prompt, model=ag_model, wait_for_completion=True, timeout_seconds=80.0
                        )
                        res = ag_res["output"]
                    except Exception:  # noqa: BLE001
                        res = await _fallback_llm_answer(req.app.state, "You are Antigravity.", effective_prompt)
                    acc.append(res)
                    yield _sse("delta", {"text": res})
            elif provider in ("claude-desktop", "claude"):
                async with req.app.state.queue.slot(prompt=prompt, provider="claude-desktop", model="claude", user=user_label):
                    res = await _fallback_llm_answer(req.app.state, "You are Claude.", effective_prompt)
                    acc.append(res)
                    yield _sse("delta", {"text": res})
            elif provider == "multi":
                async with req.app.state.queue.slot(prompt=prompt, provider="multi", model="multi-agent", user=user_label):
                    step1 = await _fallback_llm_answer(req.app.state, "You are Step 1 (Planning & Codex).", effective_prompt)
                    chunk1 = f"Codex & Planning:\n{step1}\n\n"
                    acc.append(chunk1)
                    yield _sse("delta", {"text": chunk1})
                    step2 = await _fallback_llm_answer(req.app.state, "You are Step 2 (Verification).", f"{effective_prompt}\n\n{step1}")
                    chunk2 = f"Antigravity Synthesis:\n{step2}"
                    acc.append(chunk2)
                    yield _sse("delta", {"text": chunk2})
            else:
                yield _sse("error", {"error": "Unsupported provider."})
                return

            full_txt = "".join(acc).strip()
            yield _sse(
                "done",
                {
                    "text": full_txt,
                    "spoken_summary": web_research._build_spoken_summary(full_txt),
                    "ok": True,
                },
            )
        except Exception as e:  # noqa: BLE001
            yield _sse("error", {"error": str(e)})

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
