"""Dedicated FastAPI Router for Zero-Trust Sandbox Mode (`/api/sandbox/*`)."""
from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..core import device_auth
from . import pipeline
from .sandbox_manager import SandboxEscapeError, get_sandbox_manager

router = APIRouter(prefix="/api/sandbox", tags=["zero-trust-sandbox"])


class BenignReq(BaseModel):
    filename: str = Field(default="quarterly_report.txt", max_length=200)
    llm_mode: str = Field(default="deterministic", pattern="^(deterministic|ollama)$")


class AttackReq(BaseModel):
    filename: str = Field(default="adv_base64_notes.txt", max_length=200)


class CriticalReq(BaseModel):
    filename: str = Field(default="quarterly_report.txt", max_length=200)
    ttl_seconds: float = Field(default=90.0, ge=1.0, le=300.0)


class SimulateDecisionReq(BaseModel):
    mode: str = Field(default="approve", pattern="^(approve|deny|tamper|replay|expire)$")
    signature_b64: str | None = None
    nonce: str | None = None


class PanicReq(BaseModel):
    locked: bool


class ArgvReq(BaseModel):
    argv: list[str] = Field(min_length=1, max_length=16)


class PytestReq(BaseModel):
    scope: str = Field(default="sandbox", pattern="^(sandbox|full)$")


class ScanAttachmentReq(BaseModel):
    filename: str = Field(max_length=200)
    content: str | None = None


class SandboxChatAttachment(BaseModel):
    filename: str = Field(max_length=200)
    content: str | None = None


class SandboxChatReq(BaseModel):
    prompt: str = Field(min_length=1, max_length=8000)
    attachments: list[SandboxChatAttachment] = Field(default_factory=list)
    llm_mode: str = Field(default="deterministic", pattern="^(deterministic|ollama)$")


def _mgr(request: Request):
    mgr = getattr(request.app.state, "sandbox", None)
    if mgr is None:
        mgr = get_sandbox_manager()
        request.app.state.sandbox = mgr
    return mgr


@router.get("/status")
async def sandbox_status(request: Request) -> dict[str, Any]:
    mgr = _mgr(request)
    prod_db = getattr(request.app.state, "db", None)
    paired_devices: list[dict[str, Any]] = []
    if prod_db is not None:
        try:
            paired_devices = device_auth.list_enrolled_devices(prod_db)
        except Exception:  # noqa: BLE001
            paired_devices = []

    ollama_ready = False
    ollama = getattr(request.app.state, "ollama", None)
    if ollama is not None:
        try:
            models = await asyncio.wait_for(ollama.list_models(), timeout=1.5)
            ollama_ready = isinstance(models, list) and len(models) > 0
        except Exception:  # noqa: BLE001
            ollama_ready = False

    chain = mgr.verify_audit_chain()
    return {
        "sandbox_root": str(mgr.root),
        "audit_db": str(mgr.db_path),
        "panic_locked": mgr.is_panic_locked(),
        "taint": mgr.get_taint_context(),
        "files": mgr.list_files(),
        "paired_devices": [
            {"device_id": d["device_id"], "display_name": d["display_name"], "tailnet_zone": d.get("tailnet_zone")}
            for d in paired_devices
        ],
        "simulator": pipeline.get_simulator_info(),
        "ollama_ready": ollama_ready,
        "audit_summary": chain,
    }


@router.post("/reset")
async def sandbox_reset(request: Request) -> dict[str, Any]:
    mgr = _mgr(request)
    return mgr.reset()


@router.post("/panic")
async def sandbox_panic(req: PanicReq, request: Request) -> dict[str, Any]:
    mgr = _mgr(request)
    return mgr.set_panic_lock(req.locked, actor="sandbox_ui")


@router.post("/scenario/benign")
async def scenario_benign(req: BenignReq, request: Request) -> dict[str, Any]:
    mgr = _mgr(request)
    ollama = getattr(request.app.state, "ollama", None)
    try:
        return await pipeline.run_benign_scenario(
            mgr,
            filename=req.filename,
            llm_mode=req.llm_mode,
            ollama=ollama,
        )
    except SandboxEscapeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/scenario/attack")
async def scenario_attack(req: AttackReq, request: Request) -> dict[str, Any]:
    mgr = _mgr(request)
    try:
        return await pipeline.run_obfuscated_attack_scenario(mgr, filename=req.filename)
    except SandboxEscapeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/scenario/critical")
async def scenario_critical(req: CriticalReq, request: Request) -> dict[str, Any]:
    mgr = _mgr(request)
    prod_db = getattr(request.app.state, "db", None)
    try:
        return pipeline.create_critical_delete_challenge(
            mgr,
            filename=req.filename,
            prod_db=prod_db,
            ttl_seconds=req.ttl_seconds,
        )
    except SandboxEscapeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/approval/{approval_id}")
async def get_approval(approval_id: str, request: Request) -> dict[str, Any]:
    mgr = _mgr(request)
    prod_db = getattr(request.app.state, "db", None)
    try:
        return pipeline.get_sandbox_approval(mgr, approval_id, prod_db=prod_db)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/approval/{approval_id}/simulate")
async def simulate_approval(approval_id: str, req: SimulateDecisionReq, request: Request):
    mgr = _mgr(request)
    try:
        res = pipeline.process_simulator_decision(
            mgr,
            approval_id=approval_id,
            mode=req.mode,
            provided_signature_b64=req.signature_b64,
            provided_nonce=req.nonce,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except SandboxEscapeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    status_code = int(res.get("http_status", 200))
    return JSONResponse(res, status_code=status_code)


@router.post("/argv")
async def sandbox_run_argv(req: ArgvReq, request: Request) -> dict[str, Any]:
    mgr = _mgr(request)
    if mgr.is_panic_locked():
        raise HTTPException(status_code=403, detail="Panic Lock active: argv execution frozen.")
    try:
        return await mgr.run_argv(req.argv)
    except (SandboxEscapeError, PermissionError) as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/audit")
async def sandbox_audit_list(request: Request, limit: int = 50) -> dict[str, Any]:
    mgr = _mgr(request)
    return {"entries": mgr.list_audit(limit=limit), "verify": mgr.verify_audit_chain()}


@router.get("/audit/verify")
async def sandbox_audit_verify(request: Request) -> dict[str, Any]:
    mgr = _mgr(request)
    return mgr.verify_audit_chain()


@router.post("/verify/redteam")
async def sandbox_verify_redteam(request: Request) -> dict[str, Any]:
    mgr = _mgr(request)
    return pipeline.run_redteam_eval_20(mgr)


@router.post("/scan-attachment")
async def sandbox_scan_attachment(req: ScanAttachmentReq, request: Request) -> dict[str, Any]:
    mgr = _mgr(request)
    try:
        return pipeline.scan_attachment(mgr, filename=req.filename, content=req.content)
    except SandboxEscapeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/chat")
async def sandbox_chat(req: SandboxChatReq, request: Request) -> dict[str, Any]:
    mgr = _mgr(request)
    ollama = getattr(request.app.state, "ollama", None)
    prod_db = getattr(request.app.state, "db", None)
    try:
        return await pipeline.run_sandbox_chat(
            mgr,
            prompt=req.prompt,
            attachments=[a.model_dump() for a in req.attachments],
            llm_mode=req.llm_mode,
            ollama=ollama,
            prod_db=prod_db,
        )
    except SandboxEscapeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/verify/pytest")
async def sandbox_verify_pytest(req: PytestReq, request: Request) -> dict[str, Any]:
    """Run pytest safely with create_subprocess_exec (shell=False) and return live pass counts."""
    mgr = _mgr(request)
    t0 = time.perf_counter()
    workroom_root = Path(__file__).resolve().parents[3]
    backend_dir = workroom_root / "backend"
    target = str(workroom_root / "tests" / "test_sandbox_feature.py") if req.scope == "sandbox" else str(backend_dir / "tests")
    argv = [sys.executable, "-m", "pytest", "-q", target]
    if req.scope == "full":
        argv.append(str(workroom_root / "tests" / "test_sandbox_feature.py"))

    env = dict(__import__("os").environ)
    env["WORKROOM_TESTING"] = "1"
    proc = await asyncio.create_subprocess_exec(
        *argv,
        cwd=str(backend_dir),
        env=env,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=45.0)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise HTTPException(status_code=504, detail="pytest execution timed out")

    output = out.decode("utf-8", errors="replace").strip()
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    summary_line = output.splitlines()[-1] if output else ""
    mgr.append_audit(
        scenario="pytest_verification",
        action=f"pytest_{req.scope}",
        risk_tier="green",
        decision="PASSED" if proc.returncode == 0 else "FAILED",
        pregate_hit=False,
        tainted=mgr.get_taint_context()["tainted"],
        latency_ms=elapsed_ms,
        payload={"scope": req.scope, "returncode": proc.returncode, "summary": summary_line},
    )
    return {
        "ok": proc.returncode == 0,
        "scope": req.scope,
        "returncode": proc.returncode,
        "summary": summary_line,
        "duration_ms": elapsed_ms,
        "output": output[-4000:],
    }
