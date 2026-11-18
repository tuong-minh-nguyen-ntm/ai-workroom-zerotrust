"""Phase 5: Tool Registry & Coding, Research, Automation Agents with strict workspace sandbox,
secret file blocking, command allowlist, and mandatory user approval for side-effect actions."""
import asyncio
import difflib
import json
import re
import shlex
import uuid
from pathlib import Path

from ..core import app_settings
from ..db import now

SECRET_PATTERNS = re.compile(
    r"(^|/)\.env($|\.)|id_rsa|id_ed25519|\.pem$|\.key$|\.p12$|keychain|credentials|secrets?\.json|\.git/config",
    re.I,
)


class AgentError(Exception):
    def __init__(self, msg: str, status: int = 400):
        super().__init__(msg)
        self.status = status


def _resolve_in_workspaces(path_str: str, workspaces: list[str]) -> Path:
    if not workspaces:
        raise AgentError("Chưa cấu hình workspace được cấp quyền trong Settings.")
    p = Path(path_str).expanduser()
    if not p.is_absolute():
        p = Path(workspaces[0]) / p
    rp = p.resolve()
    allowed = [Path(w).resolve() for w in workspaces]
    if not any(rp == w or w in rp.parents for w in allowed):
        raise AgentError(f"Truy cập bị từ chối: '{path_str}' nằm ngoài workspace được cấp quyền.", 403)
    if SECRET_PATTERNS.search(str(rp)):
        raise AgentError(f"Truy cập bị từ chối: '{rp.name}' là file nhạy cảm/credential.", 403)
    return rp


TOOL_REGISTRY = {
    "list_files": {
        "name": "list_files",
        "description": "Liệt kê các file trong workspace được cấp quyền.",
        "schema": {"type": "object", "properties": {"subdir": {"type": "string"}}, "required": []},
        "permissions": ["read"],
        "timeout": 10,
        "side_effect": False,
        "confirmation_required": False,
    },
    "read_file": {
        "name": "read_file",
        "description": "Đọc nội dung file trong workspace (chặn file .env, key, credential).",
        "schema": {"type": "object", "properties": {"path": {"type": "string"}, "max_lines": {"type": "integer"}}, "required": ["path"]},
        "permissions": ["read"],
        "timeout": 10,
        "side_effect": False,
        "confirmation_required": False,
    },
    "search_code": {
        "name": "search_code",
        "description": "Tìm kiếm chuỗi hoặc symbol trong các file thuộc workspace.",
        "schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
        "permissions": ["read"],
        "timeout": 15,
        "side_effect": False,
        "confirmation_required": False,
    },
    "propose_patch": {
        "name": "propose_patch",
        "description": "Đề xuất chỉnh sửa file với bản xem trước unified diff. Yêu cầu người dùng bấm Approve trước khi ghi.",
        "schema": {"type": "object", "properties": {"path": {"type": "string"}, "new_content": {"type": "string"}}, "required": ["path", "new_content"]},
        "permissions": ["write"],
        "timeout": 10,
        "side_effect": True,
        "confirmation_required": True,
    },
    "run_allowed_command": {
        "name": "run_allowed_command",
        "description": "Chạy lệnh test/lint nằm trong allowlist. Yêu cầu người dùng bấm Approve trước khi thực thi.",
        "schema": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]},
        "permissions": ["execute"],
        "timeout": 60,
        "side_effect": True,
        "confirmation_required": True,
    },
}


class AgentService:
    def __init__(self, db, ollama, models, rag):
        self.db, self.ollama, self.models, self.rag = db, ollama, models, rag
        self._cancelled: set[str] = set()

    def tools(self) -> list[dict]:
        return list(TOOL_REGISTRY.values())

    def list_tasks(self, limit: int = 50) -> list[dict]:
        rows = self.db.query("SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?", (limit,))
        return [self._deserialize(r) for r in rows]

    def get_task(self, tid: str) -> dict | None:
        rows = self.db.query("SELECT * FROM tasks WHERE id=?", (tid,))
        return self._deserialize(rows[0]) if rows else None

    def _deserialize(self, r: dict) -> dict:
        return {
            **r,
            "input": json.loads(r["input"]) if r["input"] else {},
            "steps": json.loads(r["steps"]) if r["steps"] else [],
            "pending_action": json.loads(r["pending_action"]) if r.get("pending_action") else None,
        }

    def _save_task(self, tid: str, status: str, steps: list, result: str | None = None,
                   error: str | None = None, pending: dict | None = None):
        self.db.execute(
            "UPDATE tasks SET status=?, steps=?, result=?, error=?, pending_action=?, updated_at=? WHERE id=?",
            (status, json.dumps(steps, ensure_ascii=False), result, error,
             json.dumps(pending, ensure_ascii=False) if pending else None, now(), tid),
        )

    # ---------- Tool implementations ----------
    def exec_list_files(self, workspaces: list[str], subdir: str = "") -> list[str]:
        root = _resolve_in_workspaces(subdir or ".", workspaces)
        out = []
        for p in sorted(root.rglob("*")):
            if any(part.startswith(".") or part in ("node_modules", "__pycache__", ".venv", "venv") for part in p.parts):
                continue
            if p.is_file() and not SECRET_PATTERNS.search(str(p)):
                out.append(str(p.relative_to(Path(workspaces[0]).resolve())))
                if len(out) >= 200:
                    break
        return out

    def exec_read_file(self, workspaces: list[str], path: str, max_lines: int = 200) -> str:
        rp = _resolve_in_workspaces(path, workspaces)
        if not rp.is_file():
            raise AgentError(f"File không tồn tại: {path}", 404)
        lines = rp.read_text("utf-8", errors="replace").splitlines()
        return "\n".join(f"{i+1}: {line}" for i, line in enumerate(lines[:max_lines]))

    def exec_search_code(self, workspaces: list[str], query: str) -> list[dict]:
        if not query.strip():
            raise AgentError("Query không được rỗng")
        root = _resolve_in_workspaces(".", workspaces)
        hits = []
        for p in sorted(root.rglob("*")):
            if any(part.startswith(".") or part in ("node_modules", "__pycache__", ".venv", "venv") for part in p.parts):
                continue
            if not p.is_file() or p.stat().st_size > 512_000 or SECRET_PATTERNS.search(str(p)):
                continue
            try:
                for idx, line in enumerate(p.read_text("utf-8", errors="ignore").splitlines(), 1):
                    if query.lower() in line.lower():
                        hits.append({"file": str(p.relative_to(root)), "line": idx, "snippet": line.strip()[:200]})
                        if len(hits) >= 40:
                            return hits
            except Exception:  # noqa: BLE001
                continue
        return hits

    def make_patch_proposal(self, workspaces: list[str], path: str, new_content: str) -> dict:
        rp = _resolve_in_workspaces(path, workspaces)
        old = rp.read_text("utf-8", errors="replace") if rp.exists() else ""
        diff = "".join(
            difflib.unified_diff(
                old.splitlines(keepends=True),
                new_content.splitlines(keepends=True),
                fromfile=f"a/{rp.name}",
                tofile=f"b/{rp.name}",
            )
        )
        return {"type": "write_file", "tool": "propose_patch", "target": str(rp), "diff": diff or "(no changes)", "new_content": new_content}

    def make_command_proposal(self, workspaces: list[str], allowed_cmds: list[str], command: str) -> dict:
        cmd = command.strip()
        if not any(cmd == a or cmd.startswith(a + " ") for a in allowed_cmds):
            raise AgentError(f"Lệnh '{cmd}' không nằm trong allowlist ({', '.join(allowed_cmds)}).", 403)
        if any(ch in cmd for ch in (";", "&&", "||", "|", "`", "$(")):
            raise AgentError("Không cho phép chuỗi ghép shell hoặc subshell.", 403)
        cwd = str(_resolve_in_workspaces(".", workspaces))
        return {"type": "run_command", "tool": "run_allowed_command", "command": cmd, "cwd": cwd}

    # ---------- Agent Runners ----------
    async def create_and_run(self, agent: str, payload: dict) -> dict:
        if agent not in ("coding", "research", "automation"):
            raise AgentError(f"Agent không hợp lệ: {agent}", 404)
        tid, ts = str(uuid.uuid4()), now()
        self.db.execute(
            "INSERT INTO tasks(id,agent,status,input,steps,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
            (tid, agent, "running", json.dumps(payload, ensure_ascii=False), "[]", ts, ts),
        )
        self.db.audit("user", f"agent.{agent}.start", tid, payload.get("prompt", "")[:200])
        if agent == "coding":
            await self._run_coding(tid, payload)
        elif agent == "research":
            await self._run_research(tid, payload)
        else:
            await self._run_automation(tid, payload)
        return self.get_task(tid)

    async def _run_coding(self, tid: str, payload: dict):
        s = app_settings.load(self.db)
        ws = payload.get("workspaces") or s.workspaces
        if payload.get("workspaces"):
            ws = app_settings.AppSettings(workspaces=ws).workspaces
        steps = []
        try:
            action = payload.get("action", "analyze")
            if action == "list_files":
                files = self.exec_list_files(ws, payload.get("subdir", ""))
                steps.append({"tool": "list_files", "status": "done", "count": len(files)})
                self._save_task(tid, "completed", steps, result="\n".join(files))
                return
            if action == "search_code":
                hits = self.exec_search_code(ws, payload.get("query", ""))
                steps.append({"tool": "search_code", "status": "done", "hits": len(hits)})
                self._save_task(tid, "completed", steps, result=json.dumps(hits, ensure_ascii=False, indent=2))
                return
            if action == "propose_patch":
                prop = self.make_patch_proposal(ws, payload["path"], payload["new_content"])
                steps.append({"tool": "propose_patch", "status": "awaiting_approval", "target": prop["target"]})
                self._save_task(tid, "awaiting_approval", steps, result=prop["diff"], pending=prop)
                return
            if action == "run_command":
                prop = self.make_command_proposal(ws, s.allowed_commands, payload["command"])
                steps.append({"tool": "run_allowed_command", "status": "awaiting_approval", "command": prop["command"]})
                self._save_task(tid, "awaiting_approval", steps, result=f"Chờ xác nhận chạy lệnh: {prop['command']}", pending=prop)
                return

            # Default: read-only code analysis with Coding LLM
            ctx_parts = []
            if payload.get("path"):
                content = self.exec_read_file(ws, payload["path"], int(payload.get("max_lines", 200)))
                steps.append({"tool": "read_file", "path": payload["path"], "status": "done"})
                ctx_parts.append(f"File `{payload['path']}`:\n```\n{content}\n```")
            elif payload.get("query"):
                hits = self.exec_search_code(ws, payload["query"])
                steps.append({"tool": "search_code", "query": payload["query"], "hits": len(hits), "status": "done"})
                ctx_parts.append("Kết quả tìm kiếm:\n" + json.dumps(hits[:15], ensure_ascii=False, indent=2))
            else:
                files = self.exec_list_files(ws)
                steps.append({"tool": "list_files", "count": len(files), "status": "done"})
                ctx_parts.append("Danh sách file trong workspace:\n" + "\n".join(files[:80]))

            if tid in self._cancelled:
                self._save_task(tid, "cancelled", steps, error="Cancelled by user")
                return

            model = payload.get("model") or s.roles.coding
            await self.models.ensure(model)
            prompt = (
                "Bạn là Coding Assistant chạy ở chế độ READ-ONLY. Phân tích ngắn gọn, chính xác và đề xuất hướng xử lý/diff nếu cần.\n\n"
                + "\n\n".join(ctx_parts)
                + f"\n\nYêu cầu: {payload.get('prompt', 'Giải thích cấu trúc và logic code này.')}"
            )
            steps.append({"tool": "llm_generate", "model": model, "status": "running"})
            self._save_task(tid, "running", steps)
            self.models.acquire(model)
            try:
                ans = await self.ollama.chat(
                    model, [{"role": "user", "content": prompt}],
                    self.models.options_for(model, {"max_tokens": s.max_output_tokens, "think": False}),
                )
            finally:
                self.models.release(model)
            steps[-1]["status"] = "done"
            self._save_task(tid, "completed", steps, result=ans)
        except Exception as e:  # noqa: BLE001
            self._save_task(tid, "failed", steps, error=str(e))

    async def _run_research(self, tid: str, payload: dict):
        s = app_settings.load(self.db)
        question = str(payload.get("prompt", "")).strip()
        if not question:
            raise AgentError("Cần nhập câu hỏi research.")
        steps = [{"step": "decompose_and_retrieve", "mode": "local_only (web_provider=not_configured)", "status": "running"}]
        try:
            hits = []
            try:
                hits = await self.rag.search(question, s, top_k=s.rag_top_k)
            except Exception:  # noqa: BLE001
                hits = []
            steps[0].update(status="done", local_rag_hits=len(hits))
            notice = (
                "⚠️ **Chế độ Research Local**: Chưa cấu hình Web Search Provider. "
                "Báo cáo dưới đây CHỈ dựa trên kho tài liệu RAG local và kiến thức sẵn có của model local, không truy cập Internet.\n\n"
            )
            src_block = ""
            if hits:
                src_block = "Nguồn tài liệu local tìm thấy:\n" + "\n".join(
                    f"- [{i+1}] {h['filename']} (chunk {h['chunk_index']}): {h['text'][:300]}" for i, h in enumerate(hits)
                )
            else:
                src_block = "(Không tìm thấy tài liệu local nào khớp trong RAG)."

            model = payload.get("model") or s.roles.chat
            await self.models.ensure(model)
            steps.append({"step": "synthesize", "model": model, "status": "running"})
            self._save_task(tid, "running", steps)
            prompt = (
                f"Câu hỏi nghiên cứu: {question}\n\n{src_block}\n\n"
                "Hãy phân rã vấn đề, tổng hợp câu trả lời rõ ràng bằng tiếng Việt. "
                "Tách biệt rõ: (1) Thông tin trích dẫn từ tài liệu local [số], và (2) Suy luận/kiến thức nền của model."
            )
            self.models.acquire(model)
            try:
                ans = await self.ollama.chat(
                    model, [{"role": "user", "content": prompt}],
                    self.models.options_for(model, {"max_tokens": s.max_output_tokens, "think": False}),
                )
            finally:
                self.models.release(model)
            steps[-1]["status"] = "done"
            self._save_task(tid, "completed", steps, result=notice + ans)
        except Exception as e:  # noqa: BLE001
            self._save_task(tid, "failed", steps, error=str(e))

    async def _run_automation(self, tid: str, payload: dict):
        s = app_settings.load(self.db)
        wf_steps = payload.get("workflow") or [
            {"type": "rag_search", "query": payload.get("prompt", "")},
            {"type": "summarize", "prompt": payload.get("prompt", "Tóm tắt kết quả")},
        ]
        log_steps = []
        acc_text = ""
        try:
            for idx, st in enumerate(wf_steps, 1):
                if tid in self._cancelled:
                    self._save_task(tid, "cancelled", log_steps, error="Cancelled by user")
                    return
                stype = st.get("type", "summarize")
                if stype in ("write_file", "run_command", "external_action"):
                    pending = {"type": stype, "step_index": idx, **st}
                    log_steps.append({"step": idx, "type": stype, "status": "awaiting_approval"})
                    self._save_task(tid, "awaiting_approval", log_steps, result=acc_text or "Chờ phê duyệt bước có side-effect.", pending=pending)
                    return
                if stype == "rag_search":
                    q = st.get("query") or payload.get("prompt", "")
                    hits = await self.rag.search(q, s, top_k=3) if q else []
                    acc_text += "\n".join(f"[{h['filename']}] {h['text'][:250]}" for h in hits)
                    log_steps.append({"step": idx, "type": "rag_search", "hits": len(hits), "status": "done"})
                else:
                    model = payload.get("model") or s.roles.lightweight
                    await self.models.ensure(model)
                    self.models.acquire(model)
                    try:
                        out = await self.ollama.chat(
                            model,
                            [{"role": "user", "content": f"{st.get('prompt', '')}\n\nDữ liệu đầu vào:\n{acc_text}"}],
                            self.models.options_for(model, {"max_tokens": 1024, "think": False}),
                        )
                    finally:
                        self.models.release(model)
                    acc_text = out
                    log_steps.append({"step": idx, "type": stype, "model": model, "status": "done"})
            self._save_task(tid, "completed", log_steps, result=acc_text)
        except Exception as e:  # noqa: BLE001
            self._save_task(tid, "failed", log_steps, error=str(e))

    def cancel(self, tid: str) -> dict:
        t = self.get_task(tid)
        if not t:
            raise AgentError("Task không tồn tại", 404)
        self._cancelled.add(tid)
        if t["status"] in ("running", "awaiting_approval", "queued"):
            self._save_task(tid, "cancelled", t["steps"], result=t.get("result"), error="Cancelled by user")
        self.db.audit("user", "task.cancel", tid)
        return self.get_task(tid)

    async def approve(self, tid: str) -> dict:
        t = self.get_task(tid)
        if not t:
            raise AgentError("Task không tồn tại", 404)
        if t["status"] != "awaiting_approval" or not t.get("pending_action"):
            raise AgentError("Task này không ở trạng thái chờ phê duyệt.", 400)
        act = t["pending_action"]
        steps = t["steps"]
        s = app_settings.load(self.db)
        try:
            if act["type"] == "write_file":
                rp = _resolve_in_workspaces(act["target"], s.workspaces)
                rp.write_text(act["new_content"], "utf-8")
                steps.append({"tool": "write_file", "target": str(rp), "status": "approved_and_written"})
                self.db.audit("user", "task.approve.write_file", str(rp), f"task={tid}")
                self._save_task(tid, "completed", steps, result=f"Đã ghi thay đổi vào {rp.name}.")
            elif act["type"] == "run_command":
                args = shlex.split(act["command"])
                p = await asyncio.create_subprocess_exec(
                    *args, cwd=act["cwd"], stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
                )
                out, _ = await asyncio.wait_for(p.communicate(), timeout=60)
                steps.append({"tool": "run_allowed_command", "command": act["command"], "returncode": p.returncode, "status": "approved_and_executed"})
                self.db.audit("user", "task.approve.run_command", act["command"], f"rc={p.returncode}")
                self._save_task(tid, "completed" if p.returncode == 0 else "failed", steps, result=out.decode("utf-8", errors="replace")[:10000])
            else:
                steps.append({"type": act["type"], "status": "approved"})
                self.db.audit("user", "task.approve.generic", tid, act["type"])
                self._save_task(tid, "completed", steps, result="Đã phê duyệt và hoàn tất bước.")
        except Exception as e:  # noqa: BLE001
            self._save_task(tid, "failed", steps, error=str(e))
        return self.get_task(tid)
