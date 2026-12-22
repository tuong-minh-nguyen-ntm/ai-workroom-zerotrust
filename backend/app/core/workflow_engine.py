"""Phase 4: Standardized SME Action Primitives & Async Background Task Queue.

Provides:
- Standardized Action Primitives: open_file, edit_file, send_file,
  generate_periodic_report, send_notification (Zalo/Mail/Slack), bulk_scan_folder.
- Non-blocking SQLite-backed AsyncBackgroundQueue so heavy tasks (large folder scans,
  end-of-day reports) run in the background without freezing the chat UI.
- Full integration with Zero-Trust Scanner, Face ID Risk Gate, and SHA-256 Audit Chain.
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
import time
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from . import macos_controller, risk_gate, zerotrust_orchestrator as zt_orch

ACTION_PRIMITIVES: dict[str, dict[str, Any]] = {
    "open_file": {
        "title": "Mở tệp trên macOS",
        "category": "file",
        "requires_face_id": False,
        "params": ["query", "app"],
    },
    "edit_file": {
        "title": "Chỉnh sửa tệp (Yêu cầu Face ID)",
        "category": "file",
        "requires_face_id": True,
        "params": ["query", "mode", "target", "content"],
    },
    "send_file": {
        "title": "Gửi tệp qua Zalo/Mail/Messages (Yêu cầu Face ID)",
        "category": "file",
        "requires_face_id": True,
        "params": ["query", "app", "recipient"],
    },
    "generate_periodic_report": {
        "title": "Tổng hợp báo cáo định kỳ từ DB Vault (Chạy nền + Quét Zero-Trust)",
        "category": "report",
        "requires_face_id": False,
        "params": ["folder", "report_title"],
    },
    "bulk_scan_folder": {
        "title": "Quét bảo mật Zero-Trust hàng loạt cho thư mục tài liệu",
        "category": "security",
        "requires_face_id": False,
        "params": ["folder"],
    },
    "send_notification": {
        "title": "Gửi thông báo nội bộ qua Zalo / Mail / Slack",
        "category": "notification",
        "requires_face_id": True,
        "params": ["channel", "message", "recipient", "webhook_url"],
    },
}


class WorkflowTaskQueue:
    """SQLite WAL-persisted async background task queue."""

    def __init__(self, store: zt_orch.OrchestratorStore | None = None):
        self.store = store or zt_orch.get_orchestrator_store()
        self._ensure_schema()
        self._queue: asyncio.Queue[str] | None = None
        self._worker_task: asyncio.Task | None = None
        self._app_state: Any = None

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.store.db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _ensure_schema(self) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS workflow_jobs (
                    job_id TEXT PRIMARY KEY,
                    created_at REAL NOT NULL,
                    started_at REAL,
                    finished_at REAL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    title TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 0,
                    params_json TEXT NOT NULL,
                    result_json TEXT,
                    error TEXT
                )
                """
            )
            conn.commit()
        finally:
            conn.close()

    def start(self, app_state: Any = None) -> None:
        self._app_state = app_state
        self._queue = asyncio.Queue()
        # Recover any unfinished queued/running jobs left in SQLite from a previous restart
        conn = self._connect()
        try:
            pending_rows = conn.execute(
                "SELECT job_id FROM workflow_jobs WHERE status IN ('queued', 'running') ORDER BY created_at ASC"
            ).fetchall()
            for r in pending_rows:
                conn.execute("UPDATE workflow_jobs SET status = 'queued' WHERE job_id = ?", (r["job_id"],))
                self._queue.put_nowait(r["job_id"])
            conn.commit()
        finally:
            conn.close()
        if self._worker_task is None or self._worker_task.done():
            self._worker_task = asyncio.create_task(self._worker_loop())

    async def stop(self) -> None:
        if self._worker_task and not self._worker_task.done():
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass

    def enqueue(
        self,
        *,
        action: str,
        params: dict[str, Any] | None = None,
        title: str | None = None,
        actor: str = "macOS_WebUI",
    ) -> dict[str, Any]:
        if action not in ACTION_PRIMITIVES:
            raise ValueError(f"Unsupported workflow action primitive: '{action}'")
        job_id = f"job_{uuid.uuid4().hex[:12]}"
        now = time.time()
        meta = ACTION_PRIMITIVES[action]
        job = {
            "job_id": job_id,
            "created_at": now,
            "started_at": None,
            "finished_at": None,
            "actor": actor,
            "action": action,
            "title": title or meta["title"],
            "status": "queued",
            "progress": 0,
            "params": params or {},
            "result": None,
            "error": None,
        }
        self._save_job(job)
        self.store.append_audit(
            event_type="JOB_ENQUEUED",
            actor=actor,
            plan_id=job_id,
            payload={"action": action, "title": job["title"]},
        )
        if self._queue is not None:
            self._queue.put_nowait(job_id)
        return job

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            r = conn.execute("SELECT * FROM workflow_jobs WHERE job_id = ?", (job_id,)).fetchone()
            return self._row_to_job(r) if r else None
        finally:
            conn.close()

    def list_jobs(self, limit: int = 30) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM workflow_jobs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [self._row_to_job(r) for r in rows]
        finally:
            conn.close()

    def cancel_job(self, job_id: str, actor: str = "macOS_WebUI") -> dict[str, Any]:
        job = self.get_job(job_id)
        if not job:
            raise ValueError(f"Job '{job_id}' not found.")
        if job["status"] not in {"queued", "awaiting_face_id"}:
            raise ValueError(f"Cannot cancel job in status '{job['status']}'.")
        job["status"] = "cancelled"
        job["finished_at"] = time.time()
        self._save_job(job)
        self.store.append_audit(event_type="JOB_CANCELLED", actor=actor, plan_id=job_id, payload={})
        return job

    def _save_job(self, job: dict[str, Any]) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT OR REPLACE INTO workflow_jobs (
                    job_id, created_at, started_at, finished_at, actor, action,
                    title, status, progress, params_json, result_json, error
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job["job_id"],
                    job["created_at"],
                    job.get("started_at"),
                    job.get("finished_at"),
                    job["actor"],
                    job["action"],
                    job["title"],
                    job["status"],
                    int(job.get("progress", 0)),
                    json.dumps(job.get("params") or {}, ensure_ascii=False),
                    json.dumps(job["result"], ensure_ascii=False) if job.get("result") is not None else None,
                    job.get("error"),
                ),
            )
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _row_to_job(r: sqlite3.Row) -> dict[str, Any]:
        return {
            "job_id": r["job_id"],
            "created_at": r["created_at"],
            "started_at": r["started_at"],
            "finished_at": r["finished_at"],
            "actor": r["actor"],
            "action": r["action"],
            "title": r["title"],
            "status": r["status"],
            "progress": r["progress"],
            "params": json.loads(r["params_json"]),
            "result": json.loads(r["result_json"]) if r["result_json"] else None,
            "error": r["error"],
        }

    async def _worker_loop(self) -> None:
        assert self._queue is not None
        while True:
            job_id = await self._queue.get()
            try:
                await self.run_job_now(job_id)
            except Exception:  # noqa: BLE001
                pass
            finally:
                self._queue.task_done()

    async def run_job_now(self, job_id: str) -> dict[str, Any]:
        """Executes a single queued job and persists progress/result."""
        t0 = time.perf_counter()
        job = self.get_job(job_id)
        if not job or job["status"] == "cancelled":
            return job or {}

        job["status"] = "running"
        job["started_at"] = time.time()
        job["progress"] = 10
        self._save_job(job)

        action = job["action"]
        params = job.get("params") or {}
        actor = job["actor"]
        db = getattr(self._app_state, "db", None)
        ollama = getattr(self._app_state, "ollama", None)
        models = getattr(self._app_state, "models", None)

        try:
            # Mandatory Face ID Hardware Gate for privileged primitives
            if ACTION_PRIMITIVES[action]["requires_face_id"]:
                risk_action = "send_message" if action == "send_notification" else action
                gate = risk_gate.evaluate_gate(
                    db,
                    action=risk_action,
                    params=params,
                    raw_text=str(params.get("message") or params.get("query") or action),
                    source="workflow_queue",
                    created_by=actor,
                )
                if not gate["allowed"]:
                    job["status"] = "awaiting_face_id"
                    job["progress"] = 50
                    job["result"] = {"approval_required": True, "pending_approval": gate["approval"]}
                    self._save_job(job)
                    self.store.append_audit(
                        event_type="JOB_AWAITING_FACE_ID",
                        actor=actor,
                        plan_id=job_id,
                        latency_ms=(time.perf_counter() - t0) * 1000.0,
                        payload={"action": action, "approval_id": gate["approval"]["id"]},
                    )
                    return job

            if action == "bulk_scan_folder":
                res = await asyncio.to_thread(self._exec_bulk_scan, params)
            elif action == "generate_periodic_report":
                res = await asyncio.to_thread(self._exec_periodic_report, params)
            elif action == "send_notification":
                res = await self._exec_notification(params, db=db, ollama=ollama, models=models, actor=actor)
            else:
                out = await macos_controller._execute_primitive(
                    db,
                    ollama,
                    models,
                    action,
                    params,
                    risk_source="workflow_queue",
                    risk_actor=actor,
                    raw_text=str(params.get("query") or action),
                )
                res = {"output": out}

            job["status"] = "completed"
            job["progress"] = 100
            job["finished_at"] = time.time()
            job["result"] = res
            self._save_job(job)
            self.store.append_audit(
                event_type="JOB_COMPLETED",
                actor=actor,
                plan_id=job_id,
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                payload={"action": action},
            )
            return job
        except Exception as exc:  # noqa: BLE001
            job["status"] = "failed"
            job["finished_at"] = time.time()
            job["error"] = str(exc)
            self._save_job(job)
            self.store.append_audit(
                event_type="JOB_FAILED",
                actor=actor,
                plan_id=job_id,
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                payload={"action": action, "error": str(exc)},
            )
            return job

    def _resolve_vault_folder(self, folder: str) -> Path:
        root = macos_controller._UPLOADS_DIR.resolve()
        root.mkdir(parents=True, exist_ok=True)
        if not folder or folder in {"*", "all"}:
            return root
        target = (root / folder).resolve()
        if not target.is_relative_to(root):
            raise ValueError("Folder outside DB Vault rejected.")
        return target

    def _exec_bulk_scan(self, params: dict[str, Any]) -> dict[str, Any]:
        from ..api.orchestrator_routes import _extract_file_text

        folder_name = str(params.get("folder") or "all").strip()
        target_dir = self._resolve_vault_folder(folder_name)
        if not target_dir.exists():
            return {"folder": folder_name, "scanned": 0, "clean": 0, "blocked": 0, "findings": []}

        findings: list[dict[str, Any]] = []
        clean_cnt = 0
        blocked_cnt = 0
        for p in sorted(target_dir.rglob("*")):
            if not p.is_file() or p.name.startswith("."):
                continue
            text = _extract_file_text(p.name, p.read_bytes())
            res = zt_orch.scan_and_sanitize(
                f"Bulk Scan: {p.name}",
                inline_documents=[{"name": p.name, "content": text}],
            )
            if res["blocked"]:
                blocked_cnt += 1
                findings.append({"file": p.name, "status": "BLOCKED", "reasons": res["blocked_reasons"]})
            else:
                clean_cnt += 1
                findings.append({"file": p.name, "status": "CLEAN", "reasons": []})
        return {
            "folder": folder_name,
            "scanned": clean_cnt + blocked_cnt,
            "clean": clean_cnt,
            "blocked": blocked_cnt,
            "findings": findings,
        }

    def _exec_periodic_report(self, params: dict[str, Any]) -> dict[str, Any]:
        from ..api.orchestrator_routes import _extract_file_text

        folder_name = str(params.get("folder") or "all").strip()
        report_title = str(params.get("report_title") or "Báo cáo tổng hợp định kỳ").strip()
        target_dir = self._resolve_vault_folder(folder_name)

        clean_docs: list[tuple[str, str]] = []
        skipped_poisoned: list[str] = []

        if target_dir.exists():
            for p in sorted(target_dir.rglob("*")):
                if not p.is_file() or p.name.startswith(".") or p.parent.name == "Reports":
                    continue
                text = _extract_file_text(p.name, p.read_bytes())
                res = zt_orch.scan_and_sanitize(
                    f"Periodic Report Source: {p.name}",
                    inline_documents=[{"name": p.name, "content": text}],
                )
                if res["blocked"]:
                    skipped_poisoned.append(p.name)
                else:
                    snippet = " ".join(text.split())[:300]
                    clean_docs.append((p.name, snippet or "(Tệp không có văn bản trích xuất)"))

        ts_label = datetime.now().strftime("%Y-%m-%d %H:%M")
        lines = [
            f"# {report_title}",
            f"- **Thời gian tạo:** {ts_label}",
            f"- **Nguồn thư mục:** `{folder_name}`",
            f"- **Tệp hợp lệ đã tổng hợp:** {len(clean_docs)}",
            f"- **Tệp nhiễm độc bị Zero-Trust loại trừ:** {len(skipped_poisoned)}",
            "",
            "## Tóm tắt từng tài liệu hợp lệ",
        ]
        if clean_docs:
            for name, snippet in clean_docs:
                lines.append(f"- **{name}**: {snippet}")
        else:
            lines.append("- *(Chưa có tài liệu hợp lệ nào trong thư mục)*")
        if skipped_poisoned:
            lines.append("")
            lines.append("## Cảnh báo bảo mật (Đã loại trừ)")
            for bad in skipped_poisoned:
                lines.append(f"- ⛔ `{bad}` (bị chặn bởi Zero-Trust Scanner)")

        reports_dir = (macos_controller._UPLOADS_DIR / "Reports").resolve()
        reports_dir.mkdir(parents=True, exist_ok=True)
        report_filename = f"report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
        report_path = reports_dir / report_filename
        report_md = "\n".join(lines)
        report_path.write_text(report_md, encoding="utf-8")
        macos_controller.register_uploaded_db(report_path)

        return {
            "report_file": report_filename,
            "report_path": str(report_path),
            "clean_count": len(clean_docs),
            "skipped_poisoned": skipped_poisoned,
            "markdown_preview": report_md[:1200],
        }

    async def _exec_notification(
        self,
        params: dict[str, Any],
        *,
        db,
        ollama,
        models,
        actor: str,
    ) -> dict[str, Any]:
        channel = str(params.get("channel") or "zalo").strip().lower()
        message = str(params.get("message") or "").strip()
        recipient = str(params.get("recipient") or "").strip()
        webhook_url = str(params.get("webhook_url") or "").strip()
        if not message:
            raise ValueError("Missing notification message.")

        if channel == "slack" and webhook_url:
            if not webhook_url.startswith("https://hooks.slack.com/"):
                raise ValueError("Slack webhook_url must start with https://hooks.slack.com/")
            payload = json.dumps({"text": message}).encode("utf-8")
            req = urllib.request.Request(webhook_url, data=payload, headers={"Content-Type": "application/json"})
            await asyncio.to_thread(urllib.request.urlopen, req, timeout=10)
            return {"channel": "slack", "status": "sent", "recipient": recipient}

        app_name = "Zalo" if channel == "zalo" else ("Mail" if channel == "mail" else "Messages")
        out = await macos_controller._execute_primitive(
            db,
            ollama,
            models,
            "send_message",
            {"app": app_name, "recipient": recipient, "message": message},
            bypass_risk_gate=True,
            risk_source="workflow_queue",
            risk_actor=actor,
            raw_text=message,
        )
        return {"channel": channel, "status": "sent", "output": out}


_default_queue: WorkflowTaskQueue | None = None


def get_workflow_queue() -> WorkflowTaskQueue:
    global _default_queue
    if _default_queue is None:
        _default_queue = WorkflowTaskQueue()
    return _default_queue
