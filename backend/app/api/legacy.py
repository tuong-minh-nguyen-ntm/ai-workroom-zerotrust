"""Legacy Workroom endpoints, ported 1:1 from server.mjs so the existing HTML/JS works unchanged.
Ollama calls go through the shared provider + generation queue."""
import asyncio
import json
import os
import time
import uuid
from pathlib import Path

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..config import FRONTEND_DIR, settings
from ..core import tailscale_manager
from ..core.model_manager import EMBED_HINT
from ..providers.ollama_provider import ProviderError

router = APIRouter(prefix="/api")
HANDOFF_TTL_S = 6 * 3600
handoffs: dict[str, dict] = {}
_codex_state = FRONTEND_DIR / ".codex-state"
GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"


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


def gemini_key() -> str:
    """Env var or macOS Keychain (AgenticOS.GoogleAIStudio / workroom). Never returned to the browser."""
    k = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if k:
        return k
    import subprocess
    for cmd in (
        ["/usr/bin/security", "find-generic-password", "-s", "AgenticOS.GoogleAIStudio", "-a", "workroom", "-w"],
        ["/usr/bin/swift", str(FRONTEND_DIR / "keychain-gemini-read.swift")],
    ):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout.strip()
            if out:
                return out
        except Exception:  # noqa: BLE001
            continue
    return ""


async def cli_status(bin_: str, args: list[str], timeout: float = 2.5) -> dict:
    try:
        p = await asyncio.create_subprocess_exec(bin_, *args, stdout=asyncio.subprocess.PIPE,
                                                 stderr=asyncio.subprocess.DEVNULL)
    except OSError:
        return {"installed": False, "ready": False, "detail": "CLI is not installed"}
    try:
        out, _ = await asyncio.wait_for(p.communicate(), timeout)
    except asyncio.TimeoutError:
        p.terminate()
        return {"installed": True, "ready": False, "detail": "CLI is installed, but login/readiness could not be confirmed"}
    line = out.decode().strip().split("\n")[0]
    ok = p.returncode == 0
    return {"installed": True, "ready": ok,
            "detail": line or ("CLI is responding" if ok else "CLI is installed, but login may be required")}


def mcp_configured(file: Path) -> dict:
    try:
        args = json.loads(file.read_text())["mcpServers"]["agentic-os-local"].get("args", [])
        return {"configured": str(FRONTEND_DIR / "mcp-server.mjs") in args}
    except Exception:  # noqa: BLE001
        return {"configured": False}


@router.get("/health")
async def health(request: Request):
    st = request.app.state
    try:
        all_models = [m["name"] for m in await st.ollama.list_models() if not EMBED_HINT.search(m["name"])]
        # Put default chat model nemotron-3.5-lightning:latest first
        all_models.sort(key=lambda n: (0 if n == "nemotron-3.5-lightning:latest" else 1))
        local = {"connected": True, "models": all_models, "detail": "Ollama API ready (via FastAPI)"}
    except ProviderError as e:
        local = {"connected": False, "models": [], "detail": str(e)}
    codex = await cli_status(settings.codex_bin, ["login", "status"])
    home = Path.home()
    claude = mcp_configured(home / "Library/Application Support/Claude/claude_desktop_config.json")
    agy = mcp_configured(home / ".gemini/config/mcp_config.json")
    has_key = bool(gemini_key())
    return {
        "ollama": local, "codexCli": codex["installed"], "codex": codex,
        "claudeDesktop": "deep-link-prefill", "antigravityDesktop": "open-and-copy",
        "geminiApi": {"configured": has_key, "detail": "Key is stored in macOS Keychain" if has_key else "API key is not configured"},
        "mcp": {"configured": claude["configured"] or agy["configured"],
                "tools": ["ollama_list_models", "ollama_chat", "codex_read_only_review", "workroom_deliver_response"],
                "clients": {"claudeDesktop": claude, "antigravity": agy}},
        "safety": "Codex performs read-only reviews only; file changes, desktop actions, sending, and publishing require user approval.",
        "backend": "fastapi",
    }


@router.get("/news")
async def news():
    import re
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
    ai = re.compile(r"\b(ai|artificial intelligence|llm|gpt|claude|gemini|agent|ollama|open.?source model|machine learning)\b", re.I)
    stories = [x for x in items if x and x.get("type") == "story" and x.get("title") and ai.search(x["title"])][:20]
    return {"source": "Hacker News", "fetchedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "stories": [{"id": s["id"], "title": s["title"], "url": s.get("url") or f"https://news.ycombinator.com/item?id={s['id']}",
                         "score": s.get("score"), "by": s.get("by"), "time": s.get("time"), "comments": s.get("descendants", 0)}
                        for s in stories]}


async def gemini_models() -> list[dict]:
    import re
    key = gemini_key()
    if not key:
        raise ProviderError("Google AI Studio key is not saved in macOS Keychain.", 400)
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(f"{GEMINI_BASE}/models", headers={"x-goog-api-key": key})
    d = r.json() if r.content else {}
    if r.status_code != 200:
        raise ProviderError(d.get("error", {}).get("message") or f"Gemini API HTTP {r.status_code}")
    bad = re.compile(r"computer-use|robotics|deep-research|nano-banana|image|video|transcribe|tts|lyria|omni|gemini-2\.5-", re.I)
    out = []
    for m in d.get("models", []):
        methods = m.get("supportedGenerationMethods", [])
        name = str(m.get("name", "")).removeprefix("models/")
        if ("interactions.create" in methods or "generateContent" in methods) and re.match(r"^(gemini|gemma)-", name, re.I) and not bad.search(name):
            out.append({"name": name, "displayName": m.get("displayName") or name})
    priority = {"gemini-3.1-flash-lite": 0, "gemini-3.5-flash-lite": 1, "gemini-3.5-flash": 2, "gemini-3.8-flash": 3}
    out.sort(key=lambda x: (priority.get(x["name"], 99), x["name"]))
    return out


async def gemini_chat(model: str, prompt: str) -> str:
    key = gemini_key()
    if not key:
        raise ProviderError("Google AI Studio key is not saved in macOS Keychain.", 400)
    if not model:
        raise ProviderError("Choose a Gemini model from the list first.", 400)
    async with httpx.AsyncClient(timeout=120) as c:
        # 1. Try standard generateContent endpoint first (most reliable across Gemini 3.x/4.x & Gemma 4)
        r_gc = await c.post(
            f"{GEMINI_BASE}/models/{model}:generateContent",
            headers={"x-goog-api-key": key},
            json={"contents": [{"parts": [{"text": prompt}]}]},
        )
        if r_gc.status_code == 200:
            d_gc = r_gc.json()
            parts = d_gc.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            txt = "\n".join(p.get("text", "") for p in parts if p.get("text"))
            if txt:
                return txt
        # 2. Fallback to interactions endpoint
        r = await c.post(f"{GEMINI_BASE}/interactions", headers={"x-goog-api-key": key},
                         json={"model": model, "input": prompt})
    d = r.json() if r.content else {}
    if r.status_code != 200:
        raise ProviderError(d.get("error", {}).get("message") or f"Gemini API HTTP {r.status_code}")
    text = d.get("output_text") or "\n".join(o.get("text", "") for o in d.get("outputs", []) if o.get("type") == "text")
    if not text:
        raise ProviderError(f"Gemini returned status {d.get('status', 'no content')} without any text.")
    return text


async def codex_review(prompt: str) -> str:
    _codex_state.mkdir(exist_ok=True)
    env = {**os.environ, "NO_COLOR": "1", "CODEX_SQLITE_HOME": str(_codex_state)}
    try:
        p = await asyncio.create_subprocess_exec(
            settings.codex_bin, "exec", "--ignore-user-config", "--sandbox", "read-only",
            "--skip-git-repo-check", "--ephemeral", "-", cwd=FRONTEND_DIR, env=env,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    except OSError as e:
        raise ProviderError(f"Could not start Codex CLI: {e}")
    msg = ("Answer the following request. You are running in read-only mode: do not modify files, run write commands, "
           "or send data externally. If the request requires action, describe the steps instead of performing them.\n\n" + prompt)
    try:
        out, errb = await asyncio.wait_for(p.communicate(msg.encode()), 180)
    except asyncio.TimeoutError:
        p.terminate()
        raise ProviderError("Codex review timed out.", 504)
    if p.returncode != 0:
        raise ProviderError(errb.decode()[-30000:].strip() or f"Codex exited with code {p.returncode}")
    return out.decode()[:300000].strip()


@router.get("/gemini/models")
async def gemini_models_ep():
    return {"models": await gemini_models()}


def _caller_status(req: Request, d: dict | None = None) -> dict:
    ip = (req.client.host if req.client else "127.0.0.1") or "127.0.0.1"
    sim = (d or {}).get("caller_device_id") or req.headers.get("x-caller-device-id")
    return tailscale_manager.get_status(req.app.state.db, client_ip=ip, simulated_device_id=sim)["caller"]


@router.post("/desktop/handoffs", status_code=201)
async def create_handoff(req: Request):
    d = await body_json(req)
    caller = _caller_status(req, d)
    if caller.get("blocked"):
        return err(403, "Tài khoản của bạn đã bị Quản trị viên tạm khóa.")
    if not caller.get("is_admin"):
        return err(403, "Hệ thống này chỉ dành cho Quản trị viên. Người dùng chỉ được sử dụng Gemini và AI Local.")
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
    return {"taskId": task_id, "provider": t["provider"], "status": t["status"],
            "response": t.get("response"), "completedAt": t.get("completedAt")}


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


@router.post("/run")
async def run(req: Request):
    d = await body_json(req)
    caller = _caller_status(req, d)
    if caller.get("blocked"):
        return err(403, "Tài khoản của bạn đã bị Quản trị viên tạm khóa.")
    prompt = str(d.get("prompt", "")).strip()
    if not prompt:
        return err(400, "Enter a request first.")
    if len(prompt) > settings.max_prompt_chars:
        return err(413, "Request cannot exceed 12,000 characters.")
    provider = d.get("provider")
    if not caller.get("is_admin") and provider not in ("ollama", "gemini"):
        return err(403, "Hệ thống này đã bị khóa với người dùng thường. Bạn chỉ được sử dụng Gemini và AI Local.")
    user_label = caller.get("display_name") or "Local"
    if provider == "ollama":
        model, _ = req.app.state.models.route(prompt, str(d.get("model") or ""))
        async with req.app.state.queue.slot(prompt=prompt, provider="ollama", model=model, user=user_label):
            await req.app.state.models.ensure(model)
            req.app.state.models.acquire(model)
            try:
                base_opts: dict = {"max_tokens": settings.default_max_output_tokens}
                if "deepseek-r1" not in model:
                    base_opts["think"] = False
                opts = req.app.state.models.options_for(model, base_opts)
                text = await req.app.state.ollama.chat(model, [{"role": "user", "content": prompt}], opts)
            finally:
                req.app.state.models.release(model)
    elif provider == "gemini":
        gmodel = str(d.get("model") or "")
        async with req.app.state.queue.slot(prompt=prompt, provider="gemini", model=gmodel, user=user_label):
            text = await gemini_chat(gmodel, prompt)
    elif provider == "codex":
        async with req.app.state.queue.slot(prompt=prompt, provider="codex", model="codex-cli", user=user_label):
            text = await codex_review(prompt)
    else:
        return err(400, "Unsupported provider. Claude Desktop and Antigravity Desktop use app handoff mode.")
    return {"text": text, "provider": provider, "reviewRequired": True}
