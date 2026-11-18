import logging
from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse

from .agents.service import AgentService
from .api import legacy, v1
from .config import FRONTEND_DIR, settings
from .core import tailscale_manager
from .core.model_manager import ModelManager
from .core.queue import GenerationQueue
from .db import DB
from .providers.ollama_provider import OllamaProvider, ProviderError
from .rag.service import RagService

logging.basicConfig(level=settings.app_log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("localai")
STATIC_EXT = {".html", ".js", ".css", ".json", ".svg", ".png", ".ico", ".woff2"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    for sub in ("models", "databases", "documents/original", "documents/processed", "indexes", "cache", "logs", "backups"):
        (settings.data_dir / sub).mkdir(parents=True, exist_ok=True)
    app.state.db = DB(settings.db_path)
    app.state.ollama = OllamaProvider(settings.ollama_base_url, settings.ollama_keep_alive, settings.ollama_timeout_s)
    app.state.queue = GenerationQueue(settings.max_concurrent_generations, settings.max_queued_generations)
    app.state.models = ModelManager(app.state.ollama, app.state.db)
    app.state.rag = RagService(app.state.db, app.state.ollama, settings.data_dir)
    app.state.agents = AgentService(app.state.db, app.state.ollama, app.state.models, app.state.rag)
    log.info("db=%s ollama=%s", settings.db_path, settings.ollama_base_url)
    yield
    await app.state.ollama.client.aclose()


app = FastAPI(title="LocalAI Workstation", version="1.0.0", lifespan=lifespan)
app.include_router(legacy.router)
app.include_router(v1.router)


def _allowed_origin(origin: str) -> bool:
    try:
        u = urlparse(origin)
        host = (u.hostname or "").lower()
        if not host:
            return False
        if host in ("127.0.0.1", "localhost", "::1") or host.endswith(".ts.net"):
            return True
        return tailscale_manager.is_tailscale_or_local_ip(host)
    except Exception:  # noqa: BLE001
        return False


@app.middleware("http")
async def same_origin_and_tailscale_guard(request: Request, call_next):
    client_ip = (request.client.host if request.client else "127.0.0.1") or "127.0.0.1"
    if not tailscale_manager.is_tailscale_or_local_ip(client_ip):
        return JSONResponse({"error": "Access restricted to localhost and Tailscale network"}, status_code=403)
    origin = request.headers.get("origin")
    if origin and not _allowed_origin(origin):
        return JSONResponse({"error": "Origin not allowed"}, status_code=403)
    resp = await call_next(request)
    resp.headers["x-content-type-options"] = "nosniff"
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


@app.get("/{name}")
async def static(name: str):
    f = (FRONTEND_DIR / name).resolve()
    if f.parent != FRONTEND_DIR or f.suffix not in STATIC_EXT or not f.is_file():
        return PlainTextResponse("Not found", status_code=404)
    return FileResponse(f, headers={"cache-control": "no-store"})
