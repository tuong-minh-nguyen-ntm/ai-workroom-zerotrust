"""FastAPI routes for the Zero-Trust Prompt Scanner, Complexity Planner,
SSE Streaming Orchestrator, Read-Only Data/CRM SQL Guard, Hybrid RAG & Router Tracking."""
from __future__ import annotations

import csv
import io
import json
import re
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from ..core import (
    auth_context,
    export_engine,
    hybrid_rag,
    macos_controller,
    model_router,
    pii_masker,
    sql_guard,
    team_auth,
    zerotrust_orchestrator as orch,
)
from . import legacy as legacy_api

router = APIRouter(prefix="/api/v1/orchestrator", tags=["zerotrust-orchestrator"])


def _rows_to_markdown_table(rows: list[list[str]]) -> str:
    clean_rows = [[re.sub(r"\s+", " ", (c or "")).replace("|", "\\|").strip() for c in r] for r in rows if any((c or "").strip() for c in r)]
    if not clean_rows:
        return ""
    max_cols = max(len(r) for r in clean_rows)
    padded = [r + [""] * (max_cols - len(r)) for r in clean_rows]
    header = "| " + " | ".join(padded[0]) + " |"
    sep = "| " + " | ".join(["---"] * max_cols) + " |"
    body = ["| " + " | ".join(r) + " |" for r in padded[1:]]
    return "\n".join([header, sep, *body])


def _ocr_image_bytes_local(raw: bytes) -> str:
    """Best-effort local OCR using pinned `qwen2.5vl:7b` for scanned receipts/documents."""
    import base64
    import os
    import httpx
    from ..config import settings

    if os.environ.get("WORKROOM_TESTING") == "1":
        return ""
    try:
        b64 = base64.b64encode(raw).decode("ascii")
        url = f"{settings.ollama_base_url.rstrip('/')}/api/chat"
        payload = {
            "model": "qwen2.5vl:7b",
            "stream": False,
            "messages": [
                {
                    "role": "user",
                    "content": "Trích xuất chính xác toàn bộ văn bản và bảng biểu (định dạng Markdown) có trong hình ảnh này. Chỉ trả về nội dung văn bản trích xuất được.",
                    "images": [b64],
                }
            ],
            "options": {"temperature": 0.0, "num_predict": 2048},
        }
        with httpx.Client(timeout=25.0) as client:
            r = client.post(url, json=payload)
            if r.status_code == 200:
                return str((r.json().get("message") or {}).get("content") or "").strip()
    except Exception:
        return ""
    return ""


def _extract_file_text(filename: str, raw: bytes, max_chars: int = 240000) -> str:
    """Extracts text from DOCX, XLSX (multi-sheet), PPTX, PDF (120+ pages), CSV, TXT & Images (OCR)."""
    ext = Path(filename).suffix.lower()
    if ext == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            body = next((el for el in root.iter() if el.tag.endswith("}body")), root)
            parts: list[str] = []
            for child in list(body):
                if child.tag.endswith("}p"):
                    texts = [t.text for t in child.iter() if t.tag.endswith("}t") and t.text]
                    line = "".join(texts).strip()
                    if line:
                        parts.append(line)
                elif child.tag.endswith("}tbl"):
                    tbl_rows: list[list[str]] = []
                    for tr in child:
                        if tr.tag.endswith("}tr"):
                            row_cells: list[str] = []
                            for tc in tr:
                                if tc.tag.endswith("}tc"):
                                    cell_txt = " ".join(
                                        t.text.strip()
                                        for t in tc.iter()
                                        if t.tag.endswith("}t") and t.text and t.text.strip()
                                    )
                                    row_cells.append(cell_txt)
                            if row_cells:
                                tbl_rows.append(row_cells)
                    md_tbl = _rows_to_markdown_table(tbl_rows)
                    if md_tbl:
                        parts.append(md_tbl)
            return "\n\n".join(parts)[:max_chars]
        except Exception:
            return ""
    if ext in (".xlsx", ".xlsm"):
        try:
            import openpyxl  # type: ignore

            wb = openpyxl.load_workbook(io.BytesIO(raw), data_only=True, read_only=True)
            sheet_blocks: list[str] = []
            for sheet_name in wb.sheetnames[:15]:
                ws = wb[sheet_name]
                rows: list[list[str]] = []
                for idx, row in enumerate(ws.iter_rows(values_only=True)):
                    if idx >= 400:
                        break
                    str_row = ["" if v is None else str(v) for v in row]
                    if any(c.strip() for c in str_row):
                        rows.append(str_row)
                md = _rows_to_markdown_table(rows)
                if md:
                    sheet_blocks.append(f"### Sheet: {sheet_name}\n{md}")
            wb.close()
            return "\n\n".join(sheet_blocks)[:max_chars]
        except Exception:
            return ""
    if ext == ".pptx":
        try:
            from pptx import Presentation  # type: ignore

            prs = Presentation(io.BytesIO(raw))
            slide_blocks: list[str] = []
            for s_idx, slide in enumerate(prs.slides, start=1):
                s_parts: list[str] = []
                for shape in slide.shapes:
                    if getattr(shape, "has_text_frame", False) and shape.text_frame:
                        txt = shape.text_frame.text.strip()
                        if txt:
                            s_parts.append(txt)
                    if getattr(shape, "has_table", False) and shape.table:
                        t_rows = [
                            [cell.text.strip() for cell in r.cells]
                            for r in shape.table.rows
                        ]
                        md = _rows_to_markdown_table(t_rows)
                        if md:
                            s_parts.append(md)
                if s_parts:
                    slide_blocks.append(f"### Slide {s_idx}\n" + "\n".join(s_parts))
            return "\n\n".join(slide_blocks)[:max_chars]
        except Exception:
            return ""
    if ext == ".csv":
        try:
            decoded = raw.decode("utf-8", errors="ignore")
            reader = list(csv.reader(io.StringIO(decoded)))[:500]
            return _rows_to_markdown_table(reader)[:max_chars]
        except Exception:
            return ""
    if ext == ".pdf":
        try:
            import pypdf  # type: ignore

            reader = pypdf.PdfReader(io.BytesIO(raw))
            pages_txt: list[str] = []
            for p_idx, page in enumerate(reader.pages[:120], start=1):
                t = (page.extract_text() or "").strip()
                if t:
                    pages_txt.append(f"[Trang {p_idx}]\n{t}")
            return "\n\n".join(pages_txt)[:max_chars]
        except Exception:
            return ""
    if ext in (".png", ".jpg", ".jpeg", ".webp"):
        return _ocr_image_bytes_local(raw)[:max_chars]
    try:
        return raw.decode("utf-8", errors="ignore")[:max_chars]
    except Exception:
        return ""


class ScanReq(BaseModel):
    prompt: str = Field(..., min_length=1)
    attached_files: list[str] = Field(default_factory=list)
    inline_documents: list[dict[str, str]] = Field(default_factory=list)


class CreatePlanReq(BaseModel):
    prompt: str = Field(..., min_length=1)
    attached_files: list[str] = Field(default_factory=list)
    inline_documents: list[dict[str, str]] = Field(default_factory=list)
    actor: str = "macOS_WebUI"


class ApprovePlanReq(BaseModel):
    actor: str = "macOS_WebUI"
    dry_run: bool = False


class RejectPlanReq(BaseModel):
    actor: str = "macOS_WebUI"
    reason: str = "User rejected plan"


class SqlQueryReq(BaseModel):
    sql: str = Field(..., min_length=1)
    tenant_id: str = "default"
    chart_title: str = "Phân tích số liệu SME"


class ChatStreamReq(BaseModel):
    prompt: str = Field(..., min_length=1)
    session_id: str = "default_session"
    tenant_id: str = "default"
    access_level: int = Field(default=3, ge=1, le=5)
    data_sensitivity: str = "internal"
    task_type: str | None = None
    actor: str = "web_user"
    dry_run: bool = False


@router.post("/extract-and-scan")
async def orchestrator_extract_and_scan(
    request: Request,
    file: UploadFile = File(...),
    tenant_id: str = "default",
    access_level: int = 2,
    save_to_vault: bool = False,
):
    """Extracts text (DOCX/XLSX/PPTX/PDF/CSV/Image OCR), scans via Zero-Trust, and isolates
    private chat attachments per-user (NEVER leaks into shared Hybrid RAG unless save_to_vault=True)."""
    import uuid as _uuid

    caller = auth_context.current_device.get() or {}
    uid = re.sub(r"[^a-zA-Z0-9_\-]+", "_", str(caller.get("user_id") or caller.get("id") or "owner"))[:40]
    caller_lvl = int(caller.get("access_level", 5 if caller.get("is_admin", True) else 1))
    safe_name = Path(file.filename or "attachment.txt").name
    if not safe_name or safe_name in {".", ".."}:
        raise HTTPException(400, "Invalid filename.")
    raw = await file.read()
    extracted = _extract_file_text(safe_name, raw)
    scan_res = orch.scan_and_sanitize(
        f"Attached document: {safe_name}",
        inline_documents=[{"name": safe_name, "content": extracted}],
    )
    if not scan_res["blocked"]:
        # Isolate per-user with unique prefix so users never overwrite or read each other's chat attachments
        target_dir = (macos_controller._UPLOADS_DIR / "Chat_Attachments" / uid).resolve()
        target_dir.mkdir(parents=True, exist_ok=True)
        unique_name = f"{_uuid.uuid4().hex[:8]}_{safe_name}"
        dest = (target_dir / unique_name).resolve()
        if dest.is_relative_to(macos_controller._UPLOADS_DIR.resolve()):
            dest.write_bytes(raw)
        if save_to_vault and extracted:
            eff_lvl = min(max(1, int(access_level)), caller_lvl)
            hybrid_rag.get_hybrid_rag().index_document(
                doc_name=safe_name,
                folder="Mac_Default",
                text=extracted,
                tenant_id=tenant_id,
                access_level=eff_lvl,
            )
    else:
        team_auth.get_team_store().record_usage(
            user_id=uid,
            username=str(caller.get("username") or "owner"),
            action="attachment_scan",
            blocked=True,
            query_preview=safe_name,
        )
    return {
        "ok": not scan_res["blocked"],
        "filename": safe_name,
        "char_count": len(extracted),
        "blocked": scan_res["blocked"],
        "blocked_reasons": scan_res["blocked_reasons"],
        "safe_text": "\n".join(scan_res.get("safe_context_blocks") or []),
        "isolated_for_user": uid,
        "indexed_in_shared_rag": bool(save_to_vault and not scan_res["blocked"]),
        "stages": scan_res["stages"],
    }


@router.post("/scan")
async def orchestrator_scan(body: ScanReq):
    """Runs the 4-layer Zero-Trust Security Scanner directly on prompt + attached files."""
    return orch.scan_and_sanitize(
        body.prompt,
        attached_files=body.attached_files,
        inline_documents=body.inline_documents,
    )


@router.post("/plan")
async def orchestrator_create_plan(request: Request, body: CreatePlanReq):
    """Scans prompt & files via Zero-Trust, then builds a complexity-routed Plan awaiting Human Approval."""
    st = request.app.state
    return orch.create_execution_plan(
        st.db,
        prompt=body.prompt,
        attached_files=body.attached_files,
        inline_documents=body.inline_documents,
        actor=body.actor,
    )


@router.get("/plans")
async def orchestrator_list_plans(limit: int = 30):
    store = orch.get_orchestrator_store()
    return {"plans": store.list_plans(limit=limit)}


@router.get("/plans/{plan_id}")
async def orchestrator_get_plan(plan_id: str):
    store = orch.get_orchestrator_store()
    plan = store.get_plan(plan_id)
    if not plan:
        raise HTTPException(404, f"Plan '{plan_id}' not found.")
    return plan


@router.post("/plans/{plan_id}/approve")
async def orchestrator_approve_plan(request: Request, plan_id: str, body: ApprovePlanReq):
    """Approves and executes a pending plan across Small Local, Large Local, Antigravity, or macOS Primitives."""
    st = request.app.state
    try:
        return await orch.approve_and_execute_plan(
            st.db,
            st.ollama,
            st.models,
            legacy_api.handoffs,
            plan_id=plan_id,
            actor=body.actor,
            dry_run=body.dry_run,
        )
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/plans/{plan_id}/reject")
async def orchestrator_reject_plan(plan_id: str, body: RejectPlanReq):
    try:
        return orch.reject_plan(plan_id=plan_id, reason=body.reason, actor=body.actor)
    except ValueError as e:
        raise HTTPException(404, str(e))


@router.get("/audit/verify")
async def orchestrator_verify_audit():
    """Verifies the SHA-256 hash-chain integrity of the Orchestrator Audit Log."""
    store = orch.get_orchestrator_store()
    return store.verify_audit_chain()


# ---- Data Agent & CRM Agent Read-Only SQL Guard Endpoint ----

@router.post("/sql/query")
async def orchestrator_sql_query(body: SqlQueryReq):
    """Executes a read-only SELECT/CTE query through sqlglot SQL Guard and returns rows + ECharts option."""
    try:
        return sql_guard.get_business_db().execute_readonly_sql(
            body.sql,
            tenant_id=body.tenant_id,
            chart_title=body.chart_title,
        )
    except sql_guard.SQLGuardError as e:
        raise HTTPException(403, str(e))


# ---- Router Capacity & Observability Traces ----

@router.get("/router/status")
async def orchestrator_router_status():
    return model_router.get_model_router().get_capacity_status()


@router.get("/router/traces")
async def orchestrator_router_traces(limit: int = 50, tenant_id: str | None = None):
    return {"traces": model_router.get_model_router().list_traces(limit=limit, tenant_id=tenant_id)}


# ---- Server-Sent Events (SSE) Streaming Chat Orchestrator ----

def _sse_event(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _classify_agent_intent(clean_prompt: str) -> tuple[str, str]:
    low = clean_prompt.lower()
    if any(k in low for k in ("gửi file", "sửa file", "gửi tin nhắn", "edit_file", "send_file", "send_message")):
        return "hitl_write", "quick_qa"
    if any(k in low for k in ("doanh thu", "chi phí", "biểu đồ", "thống kê", "số liệu", "top ", "tổng hợp doanh số", "sql")):
        return "data_agent", "sql_analysis"
    if any(k in low for k in ("khách hàng", "hoá đơn", "hóa đơn", "crm", "chăm sóc", "invoice", "customer")):
        return "crm_agent", "crm_lookup"
    return "knowledge_agent", "document_qa"


@router.post("/chat-stream")
async def orchestrator_chat_stream(request: Request, body: ChatStreamReq):
    """Real-time SSE streaming chat endpoint combining Zero-Trust Scanner, Model Router
    (10-user concurrency gate on mac-m4-pro), Loop Guard, Knowledge/Data/CRM Agents, and HITL."""
    st = request.app.state

    async def event_generator():
        t0 = time.perf_counter()
        router_mgr = model_router.get_model_router()
        store = orch.get_orchestrator_store()
        loop_guard = orch.LoopGuard(max_steps=6, max_identical_repeats=2)

        # Stage 1: Zero-Trust Scan
        yield _sse_event("stage", {"stage": "scanning", "detail": "Đang quét Zero-Trust 4 tầng..."})
        scan_res = orch.scan_and_sanitize(body.prompt)
        if scan_res["blocked"]:
            store.append_audit(
                event_type="SSE_SCAN_BLOCKED",
                actor=body.actor,
                latency_ms=scan_res["latency_ms"],
                payload={"reasons": scan_res["blocked_reasons"], "prompt": body.prompt[:300]},
            )
            yield _sse_event(
                "blocked",
                {
                    "blocked": True,
                    "reasons": scan_res["blocked_reasons"],
                    "stages": scan_res["stages"],
                },
            )
            yield _sse_event("done", {"status": "blocked"})
            return

        clean_prompt = scan_res["clean_prompt"]
        agent_name, inferred_task = _classify_agent_intent(clean_prompt)
        task_type = body.task_type or inferred_task
        route_info = router_mgr.select_route(
            task_type=task_type,
            data_sensitivity=body.data_sensitivity,
        )
        yield _sse_event(
            "stage",
            {
                "stage": "routing",
                "agent": agent_name,
                "model_requested": route_info["model_requested"],
                "model_used": route_info["model_used"],
                "node_id": route_info["node_id"],
                "capacity": router_mgr.get_capacity_status(),
            },
        )

        # Stage 2: HITL Draft Gate for write/sensitive tools
        if agent_name == "hitl_write":
            plan = orch.create_execution_plan(st.db, prompt=clean_prompt, actor=body.actor)
            yield _sse_event(
                "approval_required",
                {
                    "status": "draft",
                    "plan_id": plan["plan_id"],
                    "steps": plan["steps"],
                    "message": "Tác vụ có risk='write' đã chuyển sang trạng thái DRAFT và chờ phê duyệt thủ công.",
                },
            )
            yield _sse_event("done", {"status": "pending_approval", "plan_id": plan["plan_id"]})
            return

        # Stage 3: Execute Agent Tool under Loop Guard + 10-User Fair Concurrency Slot
        try:
            async with router_mgr.acquire_slot() as queue_wait_ms:
                if queue_wait_ms > 1.0:
                    yield _sse_event("stage", {"stage": "dequeued", "queue_wait_ms": queue_wait_ms})

                if agent_name == "data_agent":
                    sig = loop_guard.before_call("sql_readonly", {"agent": "data_agent", "tenant": body.tenant_id})
                    yield _sse_event("stage", {"stage": "tool_call", "tool": "sql_guard", "step": loop_guard.steps_taken})
                    sql_res = sql_guard.get_business_db().execute_readonly_sql(
                        "SELECT month, department, revenue_vnd, cost_vnd, deals_closed FROM sales_metrics ORDER BY month ASC",
                        tenant_id=body.tenant_id,
                        chart_title="Doanh thu & Chi phí theo tháng",
                    )
                    loop_guard.record_result(sig, sql_res["row_count"])
                    if sql_res.get("echarts_option"):
                        yield _sse_event("chart", {"echarts_option": sql_res["echarts_option"], "rows": sql_res["rows"]})
                    answer = (
                        f"Đã truy vấn thành công **{sql_res['row_count']} dòng số liệu** (Read-Only SQL Guard · `{sql_res['latency_ms']} ms`). "
                        f"Cấu hình biểu đồ ECharts đã sẵn sàng hiển thị."
                    )
                elif agent_name == "crm_agent":
                    sig = loop_guard.before_call("crm_readonly", {"agent": "crm_agent", "tenant": body.tenant_id})
                    yield _sse_event("stage", {"stage": "tool_call", "tool": "crm_lookup", "step": loop_guard.steps_taken})
                    crm_res = sql_guard.get_business_db().execute_readonly_sql(
                        "SELECT c.name, c.tier, c.region, i.invoice_no, i.amount_vnd, i.status "
                        "FROM customers c JOIN invoices i ON c.id = i.customer_id ORDER BY i.issued_date DESC",
                        tenant_id=body.tenant_id,
                        chart_title="Hoá đơn khách hàng CRM",
                    )
                    loop_guard.record_result(sig, crm_res["row_count"])
                    yield _sse_event("crm_data", {"rows": crm_res["rows"], "columns": crm_res["columns"]})
                    answer = f"CRM Agent (Read-Only) đã tra cứu **{crm_res['row_count']} bản ghi** khách hàng & hoá đơn cho tenant `{body.tenant_id}`."
                else:
                    sig = loop_guard.before_call(
                        "hybrid_rag",
                        {"q": clean_prompt[:120], "tenant": body.tenant_id, "lvl": body.access_level},
                    )
                    yield _sse_event("stage", {"stage": "tool_call", "tool": "hybrid_rag_prefilter", "step": loop_guard.steps_taken})
                    ctx = hybrid_rag.get_hybrid_rag().build_context_prompt(
                        body.session_id,
                        clean_prompt,
                        include_rag=True,
                        tenant_id=body.tenant_id,
                        access_level=body.access_level,
                    )
                    loop_guard.record_result(sig, ctx["rag_hits"])
                    if body.dry_run:
                        cites = ", ".join(f"{c['id']} {c['doc_name']}" for c in ctx["citations"]) or "Không có tài liệu trích dẫn"
                        answer = f"[Knowledge Agent · {route_info['model_used']}@{route_info['node_id']}] Tìm thấy {ctx['rag_hits']} đoạn liên quan ({cites})."
                    else:
                        try:
                            model_name = route_info["model_used"]
                            await st.models.ensure(model_name)
                            st.models.acquire(model_name)
                            try:
                                answer = await st.ollama.chat(
                                    model_name,
                                    [{"role": "user", "content": ctx["prompt"]}],
                                    {"temperature": 0.2, "keep_alive": "15m"},
                                )
                                router_mgr.record_success(model_name)
                            finally:
                                st.models.release(model_name)
                        except Exception as llm_err:  # noqa: BLE001
                            router_mgr.record_failure(route_info["model_used"])
                            answer = (
                                f"Tìm thấy {ctx['rag_hits']} đoạn tài liệu liên quan (RAG {ctx['rag_latency_ms']}ms). "
                                f"(Local model đang bận: {pii_masker.mask_text(str(llm_err))})"
                            )
                    yield _sse_event("citations", {"citations": ctx["citations"]})

                # Stream answer text in clean chunks
                yield _sse_event("token", {"text": answer})
                total_ms = round((time.perf_counter() - t0) * 1000.0, 3)
                trace = router_mgr.record_trace(
                    tenant_id=body.tenant_id,
                    actor=body.actor,
                    route_info=route_info,
                    queue_wait_ms=queue_wait_ms,
                    latency_ms=total_ms,
                    prompt_text=clean_prompt,
                    completion_text=answer,
                    status="ok",
                )
                hybrid_rag.get_hybrid_rag().append_turn(
                    body.session_id, user_text=clean_prompt, assistant_text=answer
                )
                yield _sse_event("done", {"status": "ok", "trace": trace, "steps_used": loop_guard.steps_taken})
        except Exception as exc:  # noqa: BLE001
            total_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            router_mgr.record_trace(
                tenant_id=body.tenant_id,
                actor=body.actor,
                route_info=route_info,
                queue_wait_ms=0.0,
                latency_ms=total_ms,
                prompt_text=clean_prompt,
                status="error",
                error=str(exc),
            )
            yield _sse_event("error", {"error": pii_masker.mask_text(str(exc))})
            yield _sse_event("done", {"status": "error"})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---- Hybrid RAG & Conversation Memory Endpoints ----

class RagQueryReq(BaseModel):
    query: str = Field(..., min_length=1)
    top_k: int = 4
    folder: str | None = None
    tenant_id: str = "default"
    access_level: int = Field(default=5, ge=1, le=5)


class RagContextReq(BaseModel):
    session_id: str = Field(..., min_length=1)
    prompt: str = Field(..., min_length=1)
    include_rag: bool = True
    tenant_id: str = "default"
    access_level: int = Field(default=5, ge=1, le=5)


class MemoryTurnReq(BaseModel):
    session_id: str = Field(..., min_length=1)
    user_text: str
    assistant_text: str


@router.get("/sql/tables")
async def orchestrator_sql_tables():
    """Lists all whitelisted read-only SME & imported Excel/CSV tables."""
    return {"tables": sql_guard.get_business_db().list_tables()}


@router.post("/sql/import-excel")
async def orchestrator_sql_import_excel(
    request: Request,
    file: UploadFile = File(...),
    table_name: str | None = None,
    tenant_id: str = "default",
):
    """Imports a real company Excel (.xlsx) or CSV file into a read-only SQLite table for Data Agent."""
    caller = auth_context.current_device.get() or {}
    if not (caller.get("is_owner") or caller.get("is_manager") or caller.get("is_admin")):
        raise HTTPException(403, "Chỉ Quản lý hoặc Giám đốc mới được nạp bảng dữ liệu vào Data Agent.")

    safe_name = Path(file.filename or "data.xlsx").name
    ext = Path(safe_name).suffix.lower()
    raw = await file.read()
    headers: list[str] = []
    data_rows: list[list[Any]] = []
    chosen_name = table_name or Path(safe_name).stem

    if ext in (".xlsx", ".xlsm"):
        import openpyxl  # type: ignore

        wb = openpyxl.load_workbook(io.BytesIO(raw), data_only=True, read_only=True)
        ws = wb[wb.sheetnames[0]]
        all_rows = [list(r) for r in ws.iter_rows(values_only=True) if any(v is not None and str(v).strip() != "" for v in r)]
        wb.close()
        if len(all_rows) < 2:
            raise HTTPException(400, "File Excel cần có ít nhất 1 dòng tiêu đề và 1 dòng dữ liệu.")
        headers = [str(c or "") for c in all_rows[0]]
        data_rows = all_rows[1:]
    elif ext == ".csv":
        decoded = raw.decode("utf-8-sig", errors="ignore")
        all_rows = [r for r in csv.reader(io.StringIO(decoded)) if any(c.strip() for c in r)]
        if len(all_rows) < 2:
            raise HTTPException(400, "File CSV cần có ít nhất 1 dòng tiêu đề và 1 dòng dữ liệu.")
        headers = all_rows[0]
        data_rows = all_rows[1:]
    else:
        raise HTTPException(400, "Chỉ hỗ trợ định dạng .xlsx, .xlsm hoặc .csv.")

    try:
        return sql_guard.get_business_db().import_table_from_rows(
            raw_table_name=chosen_name,
            raw_columns=headers,
            rows=data_rows,
            tenant_id=tenant_id or "default",
        )
    except sql_guard.SQLGuardError as e:
        raise HTTPException(400, str(e))


@router.post("/rag/query")
async def orchestrator_rag_query(request: Request, body: RagQueryReq):
    """Pre-filtered Hybrid RAG search with server-enforced RBAC access_level."""
    caller = auth_context.current_device.get() or {}
    caller_lvl = int(caller.get("access_level", 5 if caller.get("is_admin", True) else 1))
    effective_lvl = min(body.access_level, caller_lvl)
    res = hybrid_rag.get_hybrid_rag().query(
        body.query,
        top_k=body.top_k,
        folder=body.folder,
        tenant_id=body.tenant_id,
        access_level=effective_lvl,
    )
    team_auth.get_team_store().record_usage(
        user_id=str(caller.get("user_id") or caller.get("id") or "owner"),
        username=str(caller.get("username") or "owner"),
        action="rag_query",
        model_used=res.get("embed_model", ""),
        rag_hits=len(res.get("results") or []),
        latency_ms=res.get("latency_ms", 0.0),
        query_preview=body.query,
    )
    return res


@router.post("/rag/context")
async def orchestrator_rag_context(request: Request, body: RagContextReq):
    """Builds a compact prompt combining Rolling Summary + Recent Turns + Server-RBAC Pre-Filtered Hybrid RAG."""
    from ..core import context_cache
    caller = auth_context.current_device.get() or {}
    caller_lvl = int(caller.get("access_level", 5 if caller.get("is_admin", True) else 1))
    effective_lvl = min(body.access_level, caller_lvl)
    cache = context_cache.get_context_cache()
    ckey = cache.make_key("rag_ctx", body.prompt, extra=f"{body.session_id}|{effective_lvl}|{body.include_rag}")
    cached = cache.get(ckey)
    if cached is not None:
        return {**cached, "cache_hit": True}
    res = hybrid_rag.get_hybrid_rag().build_context_prompt(
        body.session_id,
        body.prompt,
        include_rag=body.include_rag,
        tenant_id=body.tenant_id,
        access_level=effective_lvl,
    )
    team_auth.get_team_store().record_usage(
        user_id=str(caller.get("user_id") or caller.get("id") or "owner"),
        username=str(caller.get("username") or "owner"),
        action="rag_context",
        model_used="bge-m3:latest",
        rag_hits=res.get("rag_hits", 0),
        latency_ms=res.get("rag_latency_ms", 0.0),
        query_preview=body.prompt,
    )
    cache.set(ckey, res, namespace="rag_ctx", approx_tokens=max(0, len(str(res.get("context_prompt", ""))) // 4))
    return {**res, "cache_hit": False}


@router.post("/memory/turn")
async def orchestrator_memory_append(body: MemoryTurnReq):
    """Appends a chat turn and compresses older turns into a rolling conversation summary."""
    return hybrid_rag.get_hybrid_rag().append_turn(
        body.session_id, user_text=body.user_text, assistant_text=body.assistant_text
    )


@router.delete("/memory/{session_id}")
async def orchestrator_memory_clear(session_id: str):
    return hybrid_rag.get_hybrid_rag().clear_memory(session_id)


@router.post("/rag/reindex")
async def orchestrator_rag_reindex(force: bool = False):
    """Upgrades existing RAG chunks in SQLite to dense 1024-dim `bge-m3:latest` embeddings."""
    return hybrid_rag.get_hybrid_rag().reindex_all_embeddings(force=force)


# ---- Universal AX-First Screen Engine, Multi-Window Summarize & Universal Compose ----

class ScreenIndexReq(BaseModel):
    app: str = ""


class ScreenSummarizeReq(BaseModel):
    app: str = ""  # specific app name, "" for frontmost, or "all" for all open windows
    instruction: str = "Tóm tắt ngắn gọn nội dung chính đang hiển thị trên cửa sổ này."


class ScreenComposeReq(BaseModel):
    app: str = ""  # any app (Zalo, Mail, Messages, Slack, Safari, Antigravity, or "" for frontmost)
    instruction: str = Field(..., min_length=1)
    recipient: str = ""
    send: bool = False
    dry_run: bool = False


@router.get("/screen/windows")
async def orchestrator_list_open_windows():
    """Lists all open macOS application windows via native Accessibility Tree (<50ms)."""
    import asyncio

    ui_bin = Path(__file__).resolve().parents[2] / "bin" / "antigravity_ui"
    if not ui_bin.exists():
        raise HTTPException(500, "antigravity_ui helper binary not found.")
    proc = await asyncio.create_subprocess_exec(
        str(ui_bin),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=macos_controller.ENRICHED_ENV,
    )
    out_b, _ = await asyncio.wait_for(proc.communicate(b'{"mode":"list_windows"}'), timeout=10.0)
    raw = out_b.decode("utf-8", errors="replace").strip()
    return json.loads(raw.splitlines()[-1]) if raw else {"ok": False, "windows": []}


@router.post("/screen/index")
async def orchestrator_index_screen_elements(body: ScreenIndexReq):
    """AX-First Element Indexer: returns numbered [#ID] interactive elements & (x, y) coords without screenshots."""
    import asyncio

    ui_bin = Path(__file__).resolve().parents[2] / "bin" / "antigravity_ui"
    if not ui_bin.exists():
        raise HTTPException(500, "antigravity_ui helper binary not found.")
    resolved = macos_controller._resolve_app_name(body.app) if body.app.strip() else ""
    payload = json.dumps({"mode": "index_elements", "target_app": resolved}, ensure_ascii=False).encode("utf-8")
    proc = await asyncio.create_subprocess_exec(
        str(ui_bin),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=macos_controller.ENRICHED_ENV,
    )
    out_b, _ = await asyncio.wait_for(proc.communicate(payload), timeout=12.0)
    raw = out_b.decode("utf-8", errors="replace").strip()
    return json.loads(raw.splitlines()[-1]) if raw else {"ok": False, "elements": []}


@router.post("/screen/summarize")
async def orchestrator_summarize_any_window(request: Request, body: ScreenSummarizeReq):
    """Reads and summarizes ANY open window (specific app, frontmost app, or 'all' windows)."""
    st = request.app.state
    summary = await macos_controller._summarize_screen_content(
        st.db,
        st.ollama,
        st.models,
        {"app": body.app, "instruction": body.instruction},
    )
    return {"ok": True, "app": body.app or "frontmost", "summary": summary}


@router.post("/screen/compose")
async def orchestrator_compose_any_app(request: Request, body: ScreenComposeReq):
    """Drafts a message with local AI and pastes it into ANY app (visible or opened from background)."""
    st = request.app.state
    try:
        output = await macos_controller._compose_and_paste_message(
            st.db,
            st.ollama,
            st.models,
            {
                "app": body.app,
                "instruction": body.instruction,
                "recipient": body.recipient,
                "send": body.send,
                "dry_run": body.dry_run,
            },
        )
        return {"ok": True, "app": body.app or "frontmost", "sent": body.send, "output": output}
    except Exception as e:
        raise HTTPException(403 if "RiskApprovalRequired" in type(e).__name__ else 400, str(e))


class AntigravityPreviewReq(BaseModel):
    prompt: str = Field(..., min_length=1)
    attached_files: list[str] = Field(default_factory=list)
    data_sensitivity: str = "internal"
    force_antigravity: bool = False


@router.post("/antigravity/preview")
async def orchestrator_antigravity_preview(request: Request, body: AntigravityPreviewReq):
    """Evaluates complexity, runs 4-layer Zero-Trust + PII masking, and returns an editable
    prompt ready for user confirmation before sending to Antigravity."""
    preview = orch.build_antigravity_handoff_preview(
        body.prompt,
        attached_files=body.attached_files,
        data_sensitivity=body.data_sensitivity,
        force_antigravity=body.force_antigravity,
    )
    st = request.app.state
    ag_connected = False
    try:
        from ..core import antigravity_bridge

        ag_st = await antigravity_bridge.get_status(st.db)
        ag_connected = bool(ag_st.get("connected"))
    except Exception:
        ag_connected = False
    preview["antigravity_connected"] = ag_connected
    preview["core_local_models"] = list(model_router.CORE_LOCAL_MODELS)
    return preview


class AntigravityDispatchReq(BaseModel):
    prompt: str = Field(..., min_length=1)
    model: str = "pro"
    data_sensitivity: str = "internal"


@router.post("/antigravity/dispatch")
async def orchestrator_antigravity_dispatch_bg(request: Request, body: AntigravityDispatchReq):
    """Background server-side Antigravity dispatch via Connect API (never hijacks Mac host UI/clipboard).
    Falls back cleanly to local `qwen3:14b` if Antigravity Desktop is offline."""
    caller = auth_context.current_device.get() or {}
    if not (caller.get("can_use_antigravity") or caller.get("is_owner") or caller.get("is_admin")):
        raise HTTPException(403, "Tài khoản này chưa được cấp quyền đẩy tác vụ sang Antigravity.")

    scan = orch.scan_and_sanitize(body.prompt)
    if scan["blocked"]:
        raise HTTPException(403, detail={"error": "Zero-Trust BLOCKED", "blocked_reasons": scan["blocked_reasons"]})

    st = request.app.state
    user_label = caller.get("username") or caller.get("display_name") or "owner"
    ag_queue = getattr(st, "antigravity_queue", st.queue)
    t0 = time.perf_counter()
    mode_used = "antigravity_background_api"
    async with ag_queue.slot(prompt=body.prompt, provider="antigravity-bg", model=body.model, user=user_label):
        try:
            from ..core import antigravity_bridge

            ag_res = await antigravity_bridge.dispatch_command(
                st.db,
                legacy_api.handoffs,
                prompt=scan["clean_prompt"],
                model=body.model,
                wait_for_completion=True,
                timeout_seconds=75.0,
            )
            output_text = ag_res.get("output") or ""
        except Exception:
            mode_used = "local_fallback_qwen3_14b"
            output_text = await st.ollama.chat(
                "qwen3:14b",
                [{"role": "user", "content": scan["clean_prompt"]}],
                {"max_tokens": 2048, "think": False},
            )

    lat_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    team_auth.get_team_store().record_usage(
        user_id=str(caller.get("user_id") or caller.get("id") or "owner"),
        username=user_label,
        action="antigravity_dispatch",
        model_used=mode_used,
        latency_ms=lat_ms,
        query_preview=body.prompt,
    )
    return {"ok": True, "mode": mode_used, "output": output_text, "latency_ms": lat_ms}


# ---- Phase 1–3 Upgraded APIs: Context Cache, Dynamic Extensions, Planner–Executor ----

@router.get("/cache/stats")
async def cache_stats():
    from ..core import context_cache
    return {"ok": True, **context_cache.get_context_cache().stats()}


@router.post("/cache/clear")
async def cache_clear():
    from ..core import context_cache
    cleared = context_cache.get_context_cache().clear()
    return {"ok": True, "cleared": cleared}


@router.get("/extensions")
async def get_extensions():
    from ..core import dynamic_extensions
    return {"ok": True, **dynamic_extensions.list_extensions()}


class ExtensionCreateReq(BaseModel):
    kind: str = Field(..., pattern="^(skill|rule)$")
    slug: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=120)
    description: str = ""
    slash: str = ""
    triggers: list[str] = Field(default_factory=list)
    body: str = Field(..., min_length=1)


@router.post("/extensions")
async def create_extension(body: ExtensionCreateReq):
    from ..core import dynamic_extensions
    return dynamic_extensions.save_extension(
        kind=body.kind,
        slug=body.slug,
        name=body.name,
        description=body.description,
        body=body.body,
        slash=body.slash,
        triggers=body.triggers,
    )


class PlanExecuteReq(BaseModel):
    prompt: str = Field(..., min_length=1)
    thinking_level: str = Field(default="balanced", pattern="^(fast|balanced|deep)$")


@router.post("/plan-execute")
async def plan_execute(request: Request, body: PlanExecuteReq):
    from ..core import planner_executor
    scan = orch.scan_and_sanitize(body.prompt)
    if scan["blocked"]:
        raise HTTPException(403, detail={"error": "Zero-Trust BLOCKED", "blocked_reasons": scan["blocked_reasons"]})
    st = request.app.state

    async def _run_local(model_name: str, text_in: str, think: bool = False) -> str:
        await st.models.ensure(model_name)
        st.models.acquire(model_name)
        try:
            opts = st.models.options_for(model_name, {"max_tokens": 1200, "think": think})
            return await st.ollama.chat(model_name, [{"role": "user", "content": text_in}], opts)
        finally:
            st.models.release(model_name)

    async def _planner(p: str) -> str:
        try:
            return await legacy_api.gemini_chat(legacy_api.VERIFIED_GEMINI_IDS[0], p, thinking_level=body.thinking_level)
        except Exception:
            return await _run_local("qwen3:14b", p, think=False)

    async def _executor(p: str) -> str:
        try:
            return await legacy_api.gemini_chat(legacy_api.VERIFIED_GEMINI_IDS[0], p, thinking_level="fast")
        except Exception:
            return await _run_local("qwen2.5vl:7b", p, think=False)

    return await planner_executor.run_planner_executor(
        scan["clean_prompt"],
        planner_fn=_planner,
        executor_fn=_executor,
        thinking_level=body.thinking_level,
    )


class OllamaPullReq(BaseModel):
    model: str = Field(..., min_length=1, max_length=120)


@router.post("/ollama/pull")
async def pull_ollama_model(request: Request, body: OllamaPullReq):
    """Cross-platform Ollama model pull proxy for the First-Run Onboarding Wizard (macOS & Windows)."""
    import httpx
    model_name = body.model.strip()
    if not model_name or any(ch in model_name for ch in (" ", ";", "|", "&", "`")):
        raise HTTPException(400, "Invalid model name.")
    ollama_base = str(getattr(request.app.state.ollama, "base_url", "http://127.0.0.1:11434")).rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(600.0, connect=5.0)) as client:
            r = await client.post(
                f"{ollama_base}/api/pull",
                json={"name": model_name, "stream": False},
            )
            if r.status_code != 200:
                raise HTTPException(r.status_code, f"Ollama pull failed: {r.text[:300]}")
            return {"ok": True, "model": model_name, "detail": r.json() if r.content else {"status": "success"}}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, f"Cannot reach Ollama at {ollama_base}: {exc}")


# ---- Multi-Format Export API (docx, xlsx, pptx, jpeg, md) ----

class ExportDocReq(BaseModel):
    format: str = Field(default="docx", description="docx | xlsx | pptx | jpeg | md")
    title: str = "AI_Workroom_Report"
    content: str = Field(..., min_length=1)


@router.post("/export")
async def orchestrator_export_document(body: ExportDocReq):
    """Exports any AI response into Word (.docx), Excel (.xlsx), PowerPoint (.pptx), JPEG (.jpeg), or Markdown (.md)."""
    try:
        raw_bytes, mime, filename = export_engine.export_document(
            body.format, title=body.title, content=body.content
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    from urllib.parse import quote

    ascii_fallback = re.sub(r"[^a-zA-Z0-9._\-]+", "_", filename)
    headers = {
        "Content-Disposition": f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{quote(filename)}"
    }
    return Response(content=raw_bytes, media_type=mime, headers=headers)


# ---- User-Scoped Persistent Conversation History (Survives F5 & Multi-Device) ----

class SaveTurnReq(BaseModel):
    conversation_id: str | None = None
    title: str | None = None
    user_text: str = Field(..., min_length=1)
    assistant_text: str = Field(..., min_length=1)
    provider: str = "ollama"
    model: str = "qwen3:14b"


@router.get("/conversations")
async def orchestrator_list_conversations(request: Request, q: str | None = None, limit: int = 40):
    caller = auth_context.current_device.get() or {}
    uid = str(caller.get("user_id") or caller.get("id") or "__local__")
    items = request.app.state.db.list_conversations(q=q, limit=min(100, limit), user_id=uid)
    return {"user_id": uid, "conversations": items}


@router.get("/conversations/{cid}")
async def orchestrator_get_conversation(request: Request, cid: str):
    caller = auth_context.current_device.get() or {}
    uid = str(caller.get("user_id") or caller.get("id") or "__local__")
    conv = request.app.state.db.get_conversation(cid, user_id=uid)
    if not conv:
        raise HTTPException(404, "Không tìm thấy hội thoại hoặc bạn không có quyền xem.")
    return conv


@router.post("/conversations/turn")
async def orchestrator_save_conversation_turn(request: Request, body: SaveTurnReq):
    caller = auth_context.current_device.get() or {}
    uid = str(caller.get("user_id") or caller.get("id") or "__local__")
    db = request.app.state.db
    cid = body.conversation_id
    if cid:
        existing = db.get_conversation(cid, user_id=uid)
        if not existing:
            cid = None
    if not cid:
        auto_title = (body.title or body.user_text.strip().splitlines()[0])[:64] or "Phiên làm việc mới"
        created = db.create_conversation(title=auto_title, user_id=uid)
        cid = created["id"]
    db.add_message(cid, "user", body.user_text[:12000], provider=body.provider, model=body.model)
    db.add_message(cid, "assistant", body.assistant_text[:40000], provider=body.provider, model=body.model)
    return {"ok": True, "conversation_id": cid}


@router.delete("/conversations/{cid}")
async def orchestrator_delete_conversation(request: Request, cid: str):
    caller = auth_context.current_device.get() or {}
    uid = str(caller.get("user_id") or caller.get("id") or "__local__")
    ok = request.app.state.db.delete_conversation(cid, user_id=uid)
    if not ok:
        raise HTTPException(404, "Không tìm thấy hội thoại.")
    return {"ok": True, "deleted": cid}
