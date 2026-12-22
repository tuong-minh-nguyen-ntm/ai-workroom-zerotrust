import asyncio
import logging
from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse

from .agents.service import AgentService
from .api import legacy, orchestrator_routes, team_routes, v1, v3_routes, workflow_routes
from .sandbox import get_sandbox_manager
from .sandbox import router as sandbox_router
from .config import FRONTEND_DIR, settings
from .core import auth_context, macos_controller, mission_scheduler, tailscale_manager, workflow_engine
from .core.model_manager import ModelManager
from .core.queue import GenerationQueue
from .db import DB
from .providers.ollama_provider import OllamaProvider, ProviderError
from .rag.service import RagService

logging.basicConfig(level=settings.app_log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("localai")
STATIC_EXT = {".html", ".js", ".css", ".json", ".svg", ".png", ".ico", ".woff2"}


async def _prewarm_automation_model(app: FastAPI):
    try:
        assigned = macos_controller.get_assigned_automation_model(app.state.db)
        await app.state.models.load(assigned)
        log.info("Pre-warmed local automation model in 48GB RAM: %s", assigned)
    except Exception as e:  # noqa: BLE001
        log.warning("Could not pre-warm automation model on startup: %s", e)


async def _always_connected_watchdog(app: FastAPI):
    """24/7 Self-Healing Connectivity Watchdog:
    1) Keeps system/network awake (`caffeinate -s -i`) so macOS sleep=1m never drops Tailscale.
    2) Keeps Tailscale tunnel alive (`tailscale up`) and refreshes in-memory Tailnet partition cache every 20s."""
    while True:
        try:
            macos_controller.ensure_system_awake_for_remote()
            await asyncio.to_thread(tailscale_manager.ensure_tailscale_connected, app.state.db)
        except asyncio.CancelledError:
            break
        except Exception:  # noqa: BLE001
            pass
        await asyncio.sleep(20.0)


@asynccontextmanager
async def lifespan(app: FastAPI):
    for sub in ("models", "databases", "documents/original", "documents/processed", "indexes", "cache", "logs", "backups"):
        (settings.data_dir / sub).mkdir(parents=True, exist_ok=True)
    app.state.db = DB(settings.db_path)
    app.state.ollama = OllamaProvider(settings.ollama_base_url, settings.ollama_keep_alive, settings.ollama_timeout_s)
    app.state.queue = GenerationQueue(settings.max_concurrent_generations, settings.max_queued_generations)
    app.state.antigravity_queue = GenerationQueue(2, 12)  # Isolated queue so heavy Antigravity tasks never block local chat
    app.state.models = ModelManager(app.state.ollama, app.state.db)
    app.state.rag = RagService(app.state.db, app.state.ollama, settings.data_dir)
    app.state.agents = AgentService(app.state.db, app.state.ollama, app.state.models, app.state.rag)
    app.state.sandbox = get_sandbox_manager()
    macos_controller.ensure_system_awake_for_remote()
    app.state.scheduler = mission_scheduler.MissionScheduler(app.state.db, app.state.ollama, app.state.models)
    app.state.scheduler.start()
    app.state.workflow_queue = workflow_engine.get_workflow_queue()
    app.state.workflow_queue.start(app.state)
    log.info("db=%s ollama=%s", settings.db_path, settings.ollama_base_url)
    bg_warm = asyncio.create_task(_prewarm_automation_model(app))
    bg_net = asyncio.create_task(_always_connected_watchdog(app))
    yield
    bg_warm.cancel()
    bg_net.cancel()
    await app.state.workflow_queue.stop()
    app.state.scheduler.stop()
    await app.state.ollama.client.aclose()


app = FastAPI(title="LocalAI Workstation", version="3.0.0", lifespan=lifespan)
app.include_router(legacy.router)
app.include_router(v1.router)
app.include_router(v3_routes.router)
app.include_router(orchestrator_routes.router)
app.include_router(team_routes.router)
app.include_router(workflow_routes.router)
app.include_router(sandbox_router.router)


def _host_ok(host_header: str) -> bool:
    """Reject DNS-rebinding: Host must be loopback, Tailscale IP/*.ts.net, or private home LAN/*.local."""
    h = (host_header or "").strip().lower()
    if h.startswith("["):
        h = h[1:].split("]", 1)[0]
    elif h.count(":") == 1:
        h = h.rsplit(":", 1)[0]
    if auth_context.testing_enabled() and h in ("testserver", "testclient"):
        return True
    return (
        h in ("127.0.0.1", "localhost", "::1")
        or h.endswith(".ts.net")
        or h.endswith(".local")
        or auth_context.is_tailnet_ip(h)
        or auth_context.is_private_lan_ip(h)
    )


def _allowed_origin(origin: str) -> bool:
    try:
        return _host_ok(urlparse(origin).hostname or "")
    except Exception:  # noqa: BLE001
        return False


@app.middleware("http")
async def identity_guard(request: Request, call_next):
    client_ip = auth_context.normalize_ip((request.client.host if request.client else "") or "")
    if tailscale_manager.is_revoked_ip(client_ip):
        return JSONResponse({"error": "Access revoked for this Tailscale device"}, status_code=403)
    if not (
        auth_context.is_loopback(client_ip)
        or auth_context.is_tailnet_ip(client_ip)
        or auth_context.is_private_lan_ip(client_ip)
    ):
        return JSONResponse({"error": "Only localhost, Tailscale, and authenticated home LAN may connect"}, status_code=403)
    if not _host_ok(request.headers.get("host", "")):
        return JSONResponse({"error": "Host not allowed"}, status_code=403)
    origin = request.headers.get("origin")
    if origin and not _allowed_origin(origin):
        return JSONResponse({"error": "Origin not allowed"}, status_code=403)

    zone = tailscale_manager._ts_cache.get("tailnet_zone", "admin_private")
    caller = auth_context.resolve_caller(request.app.state.db, client_ip=client_ip, headers=request.headers, tailnet_zone=zone)
    path = request.url.path

    # Team Staff/Manager (`team_session`) get safe productivity APIs (RAG, Vault, SQL, Export, History)
    # while STRICTLY blocked from physical macOS host control; Shared Tailnet members keep chat-only access.
    if caller is not None and not caller.get("is_admin"):
        if path.startswith("/api/"):
            if caller.get("zone") == "team_session":
                if not auth_context.path_allowed_for_team_member(path):
                    return JSONResponse({"error": "Quyền nhân viên (Staff/Manager) không được phép điều khiển máy chủ macOS vật lý."}, status_code=403)
            elif path not in auth_context.PUBLIC_PATHS and path not in auth_context.SHARED_MEMBER_PATHS:
                return JSONResponse({"error": "Shared Tailnet member access is restricted to Gemini and Local AI chat"}, status_code=403)
    elif caller is None and path.startswith("/api/") and path not in auth_context.PUBLIC_PATHS:
        # Allow Workstation read-only sync on private Admin Tailnet or Home LAN even before pairing Workstation
        if not (
            path == "/api/v1/workstation/sync"
            and (auth_context.is_tailnet_ip(client_ip) or auth_context.is_private_lan_ip(client_ip))
            and zone == "admin_private"
        ):
            return JSONResponse({"error": "Authentication required: pair this device with an 8-digit Mac code first"}, status_code=401)

    token = auth_context.current_device.set(caller)
    try:
        resp = await call_next(request)
    finally:
        auth_context.current_device.reset(token)
    resp.headers["x-content-type-options"] = "nosniff"
    resp.headers["x-frame-options"] = "DENY"
    resp.headers["referrer-policy"] = "no-referrer"
    resp.headers.setdefault(
        "content-security-policy",
        "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; connect-src 'self' ws: wss:; frame-ancestors 'none'; base-uri 'self'",
    )
    return resp


@app.exception_handler(ProviderError)
async def provider_error(_: Request, e: ProviderError):
    return JSONResponse({"error": str(e), "code": e.code}, status_code=e.status)


@app.exception_handler(HTTPException)
async def http_error(_: Request, e: HTTPException):
    return JSONResponse({"error": e.detail}, status_code=e.status_code)


@app.get("/")
async def index():
    return FileResponse(FRONTEND_DIR / "index.html", headers={"cache-control": "no-store"})


@app.get("/dashboard")
async def security_dashboard():
    return FileResponse(FRONTEND_DIR / "security-dashboard.html", headers={"cache-control": "no-store"})


@app.get("/config/pacing.json")
async def pacing_config():
    f = (FRONTEND_DIR / "config" / "pacing.json").resolve()
    if not f.is_file():
        return PlainTextResponse("Not found", status_code=404)
    return FileResponse(f, headers={"cache-control": "no-store"})


@app.get("/assets/planets/{name}")
async def planet_asset(name: str):
    pdir = (FRONTEND_DIR / "assets" / "planets").resolve()
    f = (pdir / name).resolve()
    if f.parent != pdir or f.suffix.lower() not in {".jpg", ".jpeg", ".png"} or not f.is_file():
        return PlainTextResponse("Not found", status_code=404)
    return FileResponse(f, headers={"cache-control": "public, max-age=86400"})


@app.get("/assets/fonts/{name}")
async def font_asset(name: str):
    fdir = (FRONTEND_DIR / "assets" / "fonts").resolve()
    f = (fdir / name).resolve()
    if f.parent != fdir or f.suffix.lower() not in {".css", ".woff2", ".woff", ".ttf"} or not f.is_file():
        return PlainTextResponse("Not found", status_code=404)
    return FileResponse(f, headers={"cache-control": "public, max-age=86400"})


@app.get("/{name}")
async def static(name: str):
    f = (FRONTEND_DIR / name).resolve()
    if f.parent != FRONTEND_DIR or f.suffix not in STATIC_EXT or not f.is_file():
        return PlainTextResponse("Not found", status_code=404)
    return FileResponse(f, headers={"cache-control": "no-store"})


if __name__ == "__main__":
    import os
    import uvicorn

    host = os.environ.get("WORKROOM_HOST", "127.0.0.1")
    port = int(os.environ.get("WORKROOM_PORT", "4173"))
    uvicorn.run(app, host=host, port=port, log_level="warning")
