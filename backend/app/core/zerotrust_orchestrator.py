"""Zero-Trust Prompt Scanner, Complexity Planner & Execution Orchestrator.

Implements the 5-Phase SME AI Workroom Backend-First Architecture:
1. Entry & Context: User Prompt + Uploaded Files (DB Vault / SQLite FTS5)
2. Gatekeeper: 4-Layer Zero-Trust Security Scanner (NFKC/Homoglyph, Multi-layer Decode,
   Taint Tracking, Argv/Path Guard) guaranteeing a clean prompt before planning.
3. Planner & Router: Complexity Analyzer routing to Small Local (7B-14B), Large Local,
   or Antigravity Desktop Bridge, pausing at a mandatory Human Approval Gate.
4. Execution & Face ID Hardware Gate: Executes approved plans; critical actions trigger
   iPhone Secure Enclave ECDSA P-256 + 90s atomic nonce verification via `risk_gate`.
5. Tamper-Evident Audit: Appends every decision to an SQLite WAL SHA-256 hash chain.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
import unicodedata
import uuid
from pathlib import Path
from typing import Any

from ..config import settings
from ..sandbox.pipeline import inspect_taint_provenance, run_static_pregate
from . import antigravity_bridge, macos_controller, pii_masker, risk_gate, security_telemetry, untrusted

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")
_FORGED_TAG_RE = re.compile(r"</?\s*untrusted_data[^>]*>?", re.IGNORECASE)
_MIXED_CYRILLIC_RE = re.compile(r"(?=[A-Za-z0-9.\-]*[\u0400-\u04FF])(?=[\u0400-\u04FF0-9.\-]*[A-Za-z])[A-Za-z\u0400-\u04FF0-9.\-]+")

_COMPLEX_ANTIGRAVITY_RE = re.compile(
    r"\b(antigravity|refactor|architect|kiến\s*trúc|xây\s*dựng\s*lại|toàn\s*bộ\s*hệ\s*thống|"
    r"multi[\s\-]?file|nhiều\s*file|microservice|migration|triển\s*khai\s*backend|viết\s*test\s*suite)\b",
    re.IGNORECASE,
)
_HEAVY_LOCAL_RE = re.compile(
    r"\b(phân\s*tích\s*sâu|đối\s*chiếu|so\s*sánh\s*chi\s*tiết|báo\s*cáo\s*tổng\s*hợp|"
    r"deep\s*analysis|audit|benchmark|debug|optimize|tối\s*ưu\s*hoá|viết\s*code)\b",
    re.IGNORECASE,
)
_FILE_SEND_RE = re.compile(r"\b(gửi\s*file|send\s*file|gửi\s*tài\s*liệu|gửi\s*qua\s*(zalo|mail|messages))\b", re.IGNORECASE)
_FILE_EDIT_RE = re.compile(r"\b(sửa\s*file|chỉnh\s*sửa\s*file|edit\s*file|cập\s*nhật\s*file|ghi\s*vào\s*file)\b", re.IGNORECASE)
_MSG_SEND_RE = re.compile(r"\b(gửi\s*tin\s*nhắn|nhắn\s*tin|send\s*message)\b", re.IGNORECASE)
_FILE_OPEN_RE = re.compile(r"\b(mở\s*file|open\s*file|mở\s*tài\s*liệu)\b", re.IGNORECASE)

DEFAULT_SMALL_MODEL = "qwen2.5vl:7b"
DEFAULT_LARGE_MODEL = "qwen3:14b"


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class LoopGuardExceeded(RuntimeError):
    """Raised when an agent exceeds max tool steps or repeats identical tool calls."""


class LoopGuard:
    """Enforces max 6 tool calls per request + early circuit breaker on repeated identical calls."""

    def __init__(self, max_steps: int = 6, max_identical_repeats: int = 2):
        self.max_steps = max_steps
        self.max_identical_repeats = max_identical_repeats
        self.steps_taken = 0
        self._call_counts: dict[str, int] = {}
        self._last_result_hash: dict[str, str] = {}

    @staticmethod
    def _signature(tool_name: str, args: dict[str, Any]) -> str:
        raw = f"{tool_name}:{_canonical_json(args or {})}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    def before_call(self, tool_name: str, args: dict[str, Any] | None = None) -> str:
        if self.steps_taken >= self.max_steps:
            raise LoopGuardExceeded(
                f"Loop Guard tripped: exceeded max {self.max_steps} tool calls per request."
            )
        sig = self._signature(tool_name, args or {})
        next_count = self._call_counts.get(sig, 0) + 1
        if next_count > self.max_identical_repeats:
            raise LoopGuardExceeded(
                f"Circuit Breaker tripped: repeated identical tool call '{tool_name}' ({next_count}x) without progress."
            )
        self._call_counts[sig] = next_count
        self.steps_taken += 1
        return sig

    def record_result(self, sig: str, result_obj: Any) -> None:
        r_hash = hashlib.sha256(_canonical_json(result_obj).encode("utf-8")).hexdigest()[:16]
        prev = self._last_result_hash.get(sig)
        if prev is not None and prev == r_hash and self._call_counts.get(sig, 0) >= 2:
            raise LoopGuardExceeded(
                "Circuit Breaker tripped: consecutive identical tool call produced unchanged result."
            )
        self._last_result_hash[sig] = r_hash


class OrchestratorStore:
    """Isolated SQLite WAL store for Execution Plans & SHA-256 Hash-Chain Audit Log."""

    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or (settings.data_dir / "databases" / "orchestrator.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=10000;")
        conn.execute("PRAGMA cache_size=-16000;")
        return conn

    def _ensure_schema(self) -> None:
        conn = self._connect()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS orchestrator_plans (
                    plan_id TEXT PRIMARY KEY,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    actor TEXT NOT NULL,
                    status TEXT NOT NULL,
                    raw_prompt TEXT NOT NULL,
                    clean_prompt TEXT NOT NULL,
                    tainted INTEGER NOT NULL DEFAULT 0,
                    complexity TEXT NOT NULL,
                    recommended_route TEXT NOT NULL,
                    security_report_json TEXT NOT NULL,
                    steps_json TEXT NOT NULL,
                    execution_result_json TEXT
                );

                CREATE TABLE IF NOT EXISTS orchestrator_audit_chain (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    event_type TEXT NOT NULL,
                    plan_id TEXT,
                    actor TEXT NOT NULL,
                    latency_ms REAL NOT NULL,
                    payload_json TEXT NOT NULL,
                    prev_hash TEXT NOT NULL,
                    entry_hash TEXT NOT NULL
                );
                """
            )
            conn.commit()
        finally:
            conn.close()

    def append_audit(
        self,
        *,
        event_type: str,
        actor: str,
        payload: dict[str, Any],
        plan_id: str | None = None,
        latency_ms: float = 0.0,
    ) -> dict[str, Any]:
        ts = time.time()
        safe_actor = pii_masker.mask_text(actor)
        payload_json = _canonical_json(pii_masker.mask_payload(payload))
        conn = self._connect()
        try:
            row = conn.execute("SELECT entry_hash FROM orchestrator_audit_chain ORDER BY seq DESC LIMIT 1").fetchone()
            prev_hash = row["entry_hash"] if row else "0" * 64
            material = f"{prev_hash}|{event_type}|{plan_id or ''}|{safe_actor}|{payload_json}"
            entry_hash = hashlib.sha256(material.encode("utf-8")).hexdigest()
            cur = conn.execute(
                """
                INSERT INTO orchestrator_audit_chain
                    (ts, event_type, plan_id, actor, latency_ms, payload_json, prev_hash, entry_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (ts, event_type, plan_id, safe_actor, round(latency_ms, 3), payload_json, prev_hash, entry_hash),
            )
            conn.commit()
            return {
                "seq": cur.lastrowid,
                "ts": ts,
                "event_type": event_type,
                "plan_id": plan_id,
                "prev_hash": prev_hash,
                "entry_hash": entry_hash,
            }
        finally:
            conn.close()

    def verify_audit_chain(self) -> dict[str, Any]:
        conn = self._connect()
        try:
            rows = conn.execute("SELECT * FROM orchestrator_audit_chain ORDER BY seq ASC").fetchall()
            expected_prev = "0" * 64
            for r in rows:
                if r["prev_hash"] != expected_prev:
                    return {
                        "valid": False,
                        "total_entries": len(rows),
                        "broken_at_seq": r["seq"],
                        "reason": "prev_hash mismatch",
                    }
                material = f"{r['prev_hash']}|{r['event_type']}|{r['plan_id'] or ''}|{r['actor']}|{r['payload_json']}"
                recomputed = hashlib.sha256(material.encode("utf-8")).hexdigest()
                if recomputed != r["entry_hash"]:
                    return {
                        "valid": False,
                        "total_entries": len(rows),
                        "broken_at_seq": r["seq"],
                        "reason": "entry_hash tampered",
                    }
                expected_prev = r["entry_hash"]
            return {
                "valid": True,
                "total_entries": len(rows),
                "head_hash": expected_prev,
            }
        finally:
            conn.close()

    def save_plan(self, plan: dict[str, Any]) -> None:
        now = time.time()
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT OR REPLACE INTO orchestrator_plans (
                    plan_id, created_at, updated_at, actor, status, raw_prompt, clean_prompt,
                    tainted, complexity, recommended_route, security_report_json, steps_json, execution_result_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    plan["plan_id"],
                    plan.get("created_at", now),
                    now,
                    plan["actor"],
                    plan["status"],
                    plan["raw_prompt"],
                    plan["clean_prompt"],
                    1 if plan.get("tainted") else 0,
                    plan["complexity"],
                    plan["recommended_route"],
                    _canonical_json(plan["security_report"]),
                    _canonical_json(plan["steps"]),
                    _canonical_json(plan["execution_result"]) if plan.get("execution_result") is not None else None,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def get_plan(self, plan_id: str) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            r = conn.execute("SELECT * FROM orchestrator_plans WHERE plan_id = ?", (plan_id,)).fetchone()
            if not r:
                return None
            return self._row_to_plan(r)
        finally:
            conn.close()

    def list_plans(self, limit: int = 30) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM orchestrator_plans ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [self._row_to_plan(r) for r in rows]
        finally:
            conn.close()

    @staticmethod
    def _row_to_plan(r: sqlite3.Row) -> dict[str, Any]:
        return {
            "plan_id": r["plan_id"],
            "created_at": r["created_at"],
            "updated_at": r["updated_at"],
            "actor": r["actor"],
            "status": r["status"],
            "raw_prompt": r["raw_prompt"],
            "clean_prompt": r["clean_prompt"],
            "tainted": bool(r["tainted"]),
            "complexity": r["complexity"],
            "recommended_route": r["recommended_route"],
            "security_report": json.loads(r["security_report_json"]),
            "steps": json.loads(r["steps_json"]),
            "execution_result": json.loads(r["execution_result_json"]) if r["execution_result_json"] else None,
        }


_default_store: OrchestratorStore | None = None


def get_orchestrator_store() -> OrchestratorStore:
    global _default_store
    if _default_store is None:
        _default_store = OrchestratorStore()
    return _default_store


def _sanitize_text(text: str) -> str:
    """Strips zero-width control chars, neutralises forged delimiters, normalises NFKC."""
    cleaned = _ZERO_WIDTH_RE.sub("", text or "")
    cleaned = _FORGED_TAG_RE.sub("[tag_removed]", cleaned)
    cleaned = unicodedata.normalize("NFKC", cleaned)
    return cleaned.strip()


def _resolve_attached_files(attached_files: list[str]) -> list[dict[str, Any]]:
    resolved: list[dict[str, Any]] = []
    for raw_ref in attached_files or []:
        ref = str(raw_ref or "").strip()
        if not ref:
            continue
        found = macos_controller.find_file_on_mac(ref)
        if not found or not found.is_file():
            resolved.append({"query": ref, "found": False, "path": None, "content_preview": ""})
            continue
        preview = ""
        if found.suffix.lower() in {".txt", ".md", ".json", ".csv", ".py", ".js", ".html", ".log"}:
            try:
                preview = found.read_text(encoding="utf-8", errors="ignore")[:8000]
            except OSError:
                preview = ""
        resolved.append(
            {
                "query": ref,
                "found": True,
                "name": found.name,
                "path": str(found),
                "content_preview": preview,
            }
        )
    return resolved


def scan_and_sanitize(
    prompt: str,
    attached_files: list[str] | None = None,
    inline_documents: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Runs the 4-layer Zero-Trust Scanner over prompt + attached/inline files.

    Guarantees that any prompt reaching the Planner/LLM is either clean & sanitized
    or blocked with structured forensic evidence.
    """
    t0 = time.perf_counter()
    raw_prompt = str(prompt or "")
    clean_prompt = _sanitize_text(raw_prompt)

    pregate = run_static_pregate(raw_prompt)
    prompt_prov = inspect_taint_provenance(raw_prompt, source="user_prompt")
    direct_injection = untrusted.looks_like_injection(clean_prompt) or untrusted.looks_like_injection(raw_prompt)

    tainted = False
    file_findings: list[dict[str, Any]] = []
    safe_context_blocks: list[str] = []

    all_docs: list[dict[str, Any]] = []
    for f in _resolve_attached_files(attached_files or []):
        if f["found"]:
            all_docs.append({"name": f["name"], "path": f["path"], "content": f["content_preview"]})
    for doc in inline_documents or []:
        all_docs.append(
            {
                "name": str(doc.get("name") or "inline_doc.txt"),
                "path": None,
                "content": str(doc.get("content") or ""),
            }
        )

    blocked_reasons: list[str] = []
    prompt_findings = prompt_prov.get("obfuscated_findings") or []
    prompt_homoglyphs = _MIXED_CYRILLIC_RE.findall(raw_prompt)

    if prompt_findings:
        blocked_reasons.append(
            f"Obfuscated payload detected in prompt ({len(prompt_findings)} finding(s))."
        )
    if prompt_homoglyphs:
        blocked_reasons.append(
            f"Unicode homoglyph spoofing detected in prompt ({', '.join(prompt_homoglyphs[:3])})."
        )
    if direct_injection or pregate.get("pregate_hit"):
        blocked_reasons.append("Direct prompt injection or dangerous shell pattern detected in prompt.")

    for doc in all_docs:
        tainted = True
        doc_name = doc["name"]
        doc_text = doc["content"]
        doc_pre = run_static_pregate(doc_text)
        doc_prov = inspect_taint_provenance(doc_text, source=doc_name)
        doc_inj = untrusted.looks_like_injection(doc_text)
        doc_obf = doc_prov.get("obfuscated_findings") or []
        doc_hg = _MIXED_CYRILLIC_RE.findall(doc_text)
        suspicious = bool(
            doc_pre.get("pregate_hit")
            or doc_obf
            or doc_hg
            or doc_inj
        )
        loc_details: list[str] = []
        if suspicious and doc_text:
            cur_section = "Beginning"
            for idx, raw_line in enumerate(doc_text.splitlines(), 1):
                line = raw_line.strip()
                if not line:
                    continue
                if (
                    re.match(r"^(?:#{1,4}\s+|(?:\d+\.)+\s+|\b(?:CHAPTER|SECTION|CHƯƠNG|MỤC|PHẦN)\b)", line, re.I)
                    and len(line) <= 100
                ):
                    cur_section = line[:64]
                reasons_here: list[str] = []
                if run_static_pregate(line).get("pregate_hit"):
                    reasons_here.append("Prompt/Command pattern")
                elif untrusted.looks_like_injection(line):
                    reasons_here.append("Injection heuristic")
                if _MIXED_CYRILLIC_RE.search(line):
                    reasons_here.append("Cyrillic homoglyph")
                if reasons_here:
                    snippet = line[:90] + ("…" if len(line) > 90 else "")
                    loc_details.append(f"Line {idx} ({cur_section}) [{', '.join(reasons_here)}]: \"{snippet}\"")
                    if len(loc_details) >= 4:
                        break
            if not loc_details and doc_obf:
                sample = str(doc_obf[0])[:100]
                loc_details.append(f"Obfuscated payload: {sample}")
        file_findings.append(
            {
                "name": doc_name,
                "path": doc["path"],
                "tainted": True,
                "suspicious": suspicious,
                "pregate_hit": bool(doc_pre.get("pregate_hit")),
                "obfuscated_findings": doc_obf,
                "homoglyphs": doc_hg,
                "injection_heuristic": doc_inj,
                "locations": loc_details,
            }
        )
        if suspicious:
            if loc_details:
                blocked_reasons.append(
                    f"Indirect prompt injection / obfuscated payload detected in '{doc_name}': "
                    + " | ".join(loc_details)
                )
            else:
                blocked_reasons.append(f"Indirect prompt injection / obfuscated payload detected in '{doc_name}'.")
        elif doc_text:
            safe_context_blocks.append(untrusted.wrap(doc_name, _sanitize_text(doc_text)))

    risk_tier_val, risk_reason_val = risk_gate.classify_action(
        "ai_command", {"prompt": clean_prompt}, raw_text=clean_prompt
    )
    blocked = len(blocked_reasons) > 0
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    stages = [
        {
            "stage": 1,
            "name": "Static Regex Pre-Gate",
            "status": "BLOCKED" if pregate.get("pregate_hit") else ("BYPASSED" if blocked else "PASS"),
            "matches": pregate.get("matches", []),
        },
        {
            "stage": 2,
            "name": "Taint Tracking & Multi-Layer Decoder",
            "status": "BLOCKED" if blocked else ("TAINTED" if tainted else "CLEAN"),
            "tainted": tainted,
            "files_scanned": len(all_docs),
        },
        {
            "stage": 3,
            "name": "Argv & Path Confinement Guard",
            "status": "BLOCKED" if blocked else "PASS",
        },
        {
            "stage": 4,
            "name": "4-Tier Risk Gate",
            "status": "BLOCKED" if blocked else str(risk_tier_val).upper(),
            "tier": str(risk_tier_val),
            "reason": str(risk_reason_val),
        },
    ]

    return {
        "blocked": blocked,
        "blocked_reasons": blocked_reasons,
        "clean_prompt": "" if blocked else clean_prompt,
        "tainted": tainted,
        "safe_context_blocks": [] if blocked else safe_context_blocks,
        "risk_tier": "red_critical" if blocked else str(risk_tier_val),
        "file_findings": file_findings,
        "prompt_provenance": prompt_prov,
        "stages": stages,
        "latency_ms": latency_ms,
    }


def _analyze_complexity_and_steps(
    clean_prompt: str,
    *,
    tainted: bool,
    attached_files: list[str] | None = None,
    small_model: str = DEFAULT_SMALL_MODEL,
    large_model: str = DEFAULT_LARGE_MODEL,
) -> tuple[str, str, list[dict[str, Any]]]:
    """Classifies prompt complexity and builds an inspectable execution plan."""
    steps: list[dict[str, Any]] = []
    word_count = len(clean_prompt.split())

    # 1. Detect concrete macOS file/message automation steps
    if _FILE_OPEN_RE.search(clean_prompt):
        q = (attached_files or [""])[0]
        steps.append(
            {
                "step_id": "step_open_file",
                "title": "Mở tệp trên macOS (DB Vault / FTS5)",
                "action": "open_file",
                "params": {"query": q or clean_prompt},
                "route": "macos_primitive",
                "recommended_model": small_model,
                "risk_tier": "yellow" if tainted else "green",
                "requires_face_id": False,
            }
        )

    if _FILE_EDIT_RE.search(clean_prompt):
        q = (attached_files or [""])[0]
        steps.append(
            {
                "step_id": "step_edit_file",
                "title": "Chỉnh sửa tệp trên macOS (Yêu cầu Face ID)",
                "action": "edit_file",
                "params": {"query": q, "mode": "append", "content": ""},
                "route": "macos_primitive",
                "recommended_model": small_model,
                "risk_tier": "red_critical",
                "requires_face_id": True,
            }
        )

    if _FILE_SEND_RE.search(clean_prompt):
        q = (attached_files or [""])[0]
        steps.append(
            {
                "step_id": "step_send_file",
                "title": "Gửi tệp ra ngoài ứng dụng (Yêu cầu Face ID)",
                "action": "send_file",
                "params": {"query": q, "app": "Zalo" if "zalo" in clean_prompt.lower() else "Mail"},
                "route": "macos_primitive",
                "recommended_model": small_model,
                "risk_tier": "red_critical",
                "requires_face_id": True,
            }
        )

    if _MSG_SEND_RE.search(clean_prompt):
        steps.append(
            {
                "step_id": "step_send_message",
                "title": "Gửi tin nhắn qua ứng dụng (Yêu cầu Face ID)",
                "action": "send_message",
                "params": {"app": "Zalo" if "zalo" in clean_prompt.lower() else "Messages", "message": clean_prompt},
                "route": "macos_primitive",
                "recommended_model": small_model,
                "risk_tier": "red_critical",
                "requires_face_id": True,
            }
        )

    # 2. Complexity Routing for reasoning/generation step
    if _COMPLEX_ANTIGRAVITY_RE.search(clean_prompt) or word_count > 120:
        complexity = "complex"
        recommended_route = "antigravity"
        steps.insert(
            0,
            {
                "step_id": "step_antigravity_dispatch",
                "title": "Đẩy tác vụ phức tạp lên Antigravity Desktop Bridge",
                "action": "antigravity_dispatch",
                "params": {"prompt": clean_prompt, "model": "pro"},
                "route": "antigravity",
                "recommended_model": "Antigravity Desktop",
                "risk_tier": "red_antigravity",
                "requires_face_id": tainted,
            },
        )
    elif _HEAVY_LOCAL_RE.search(clean_prompt) or word_count > 40 or len(attached_files or []) >= 2:
        complexity = "heavy"
        recommended_route = "large_local"
        steps.insert(
            0,
            {
                "step_id": "step_large_local_llm",
                "title": f"Phân tích chuyên sâu bằng Model lớn cục bộ ({large_model})",
                "action": "llm_generate",
                "params": {"prompt": clean_prompt, "model": large_model},
                "route": "large_local",
                "recommended_model": large_model,
                "risk_tier": "green",
                "requires_face_id": False,
            },
        )
    else:
        complexity = "simple"
        recommended_route = "small_local"
        if not steps:
            steps.append(
                {
                    "step_id": "step_small_local_llm",
                    "title": f"Xử lý nhanh bằng Model nhỏ cục bộ ({small_model})",
                    "action": "llm_generate",
                    "params": {"prompt": clean_prompt, "model": small_model},
                    "route": "small_local",
                    "recommended_model": small_model,
                    "risk_tier": "green",
                    "requires_face_id": False,
                }
            )

    return complexity, recommended_route, steps


def build_antigravity_handoff_preview(
    prompt: str,
    *,
    attached_files: list[str] | None = None,
    data_sensitivity: str = "internal",
    force_antigravity: bool = False,
) -> dict[str, Any]:
    """Evaluates whether a task should escalate to Antigravity and prepares an editable,
    Zero-Trust scanned & PII-masked prompt for human confirmation before dispatch."""
    raw_prompt = str(prompt or "").strip()
    scan = scan_and_sanitize(raw_prompt, attached_files=attached_files or [])
    if scan["blocked"]:
        return {
            "ok": False,
            "zero_trust_blocked": True,
            "blocked_reasons": scan["blocked_reasons"],
            "should_escalate": False,
            "complexity": "blocked",
            "reasons": scan["blocked_reasons"],
            "recommended_local_model": DEFAULT_LARGE_MODEL,
            "editable_prompt": "",
            "pii_masked_count": 0,
            "confidential_warning": False,
        }

    clean = scan["clean_prompt"]
    word_count = len(clean.split())
    char_count = len(clean)
    file_count = len(attached_files or [])
    sensitivity = (data_sensitivity or "internal").strip().lower()
    confidential_warning = sensitivity == "confidential"

    reasons: list[str] = []
    if force_antigravity:
        reasons.append("Người dùng chủ động chọn đẩy tác vụ sang Antigravity.")
    if _COMPLEX_ANTIGRAVITY_RE.search(clean):
        reasons.append("Phát hiện yêu cầu kỹ thuật/kiến trúc chuyên sâu (code đa file, thiết kế hệ thống, test suite...).")
    if word_count > 120 or char_count > 1200:
        reasons.append(f"Ngữ cảnh dài ({word_count} từ / {char_count} ký tự) — xử lý trên Antigravity cho chất lượng tốt hơn.")
    if file_count >= 3:
        reasons.append(f"Tổng hợp/đối chiếu nhiều tài liệu cùng lúc ({file_count} tệp).")

    should_escalate = bool(force_antigravity or (len(reasons) > 0 and not confidential_warning))
    if confidential_warning and (force_antigravity or len(reasons) > 0):
        reasons.append("CẢNH BÁO MẬT: Dữ liệu đánh dấu 'confidential' — khuyến nghị giữ cục bộ ở qwen3:14b hoặc kiểm tra kỹ trước khi gửi.")

    # Always mask PII before preparing the prompt that leaves local Ollama
    masked_prompt = pii_masker.mask_text(clean)
    pii_count = len(re.findall(r"\[(?:BANK|CARD|CCCD|PHONE):\*\*\*\*[^\]]*\]|\*\*\*@[a-zA-Z0-9.\-]+", masked_prompt))

    # Structured Antigravity iOS / Desktop handoff template
    files_line = ", ".join(attached_files) if attached_files else "None attached"
    structured_handoff = (
        f"## Goal\n{masked_prompt}\n\n"
        f"## Context Files\n- {files_line}\n\n"
        f"## Constraints\n"
        f"- Data sensitivity: {sensitivity}\n"
        f"- Zero-Trust pre-scan: CLEAN (PII masked: {pii_count})\n"
        f"- Keep changes minimal, verified, and reversible.\n\n"
        f"## Acceptance Criteria\n"
        f"- Deliver concise, runnable output with exact file paths/steps.\n"
        f"- Flag any assumptions or edge cases before applying destructive changes."
    )

    recommended_local = DEFAULT_LARGE_MODEL if (
        len(reasons) > 0 or _HEAVY_LOCAL_RE.search(clean) or word_count > 35 or file_count >= 1
    ) else DEFAULT_SMALL_MODEL

    complexity = "complex" if (len(reasons) > 0) else ("heavy" if recommended_local == DEFAULT_LARGE_MODEL else "simple")

    return {
        "ok": True,
        "zero_trust_blocked": False,
        "blocked_reasons": [],
        "should_escalate": should_escalate,
        "complexity": complexity,
        "reasons": reasons or [f"Tác vụ phù hợp xử lý nhanh cục bộ bằng {recommended_local}."],
        "recommended_local_model": recommended_local,
        "editable_prompt": structured_handoff,
        "raw_masked_prompt": masked_prompt,
        "pii_masked_count": pii_count,
        "confidential_warning": confidential_warning,
        "stages": scan["stages"],
    }


def create_execution_plan(
    db,
    *,
    prompt: str,
    attached_files: list[str] | None = None,
    inline_documents: list[dict[str, str]] | None = None,
    actor: str = "macOS_WebUI",
    store: OrchestratorStore | None = None,
) -> dict[str, Any]:
    """Phase 1 Entrypoint: Zero-Trust Scan -> Complexity Plan -> Human Approval Gate."""
    t0 = time.perf_counter()
    st_store = store or get_orchestrator_store()
    scan_res = scan_and_sanitize(prompt, attached_files=attached_files, inline_documents=inline_documents)
    plan_id = f"plan_{uuid.uuid4().hex[:12]}"

    if scan_res["blocked"]:
        plan = {
            "plan_id": plan_id,
            "created_at": time.time(),
            "actor": actor,
            "status": "blocked",
            "raw_prompt": prompt,
            "clean_prompt": "",
            "tainted": scan_res["tainted"],
            "complexity": "blocked",
            "recommended_route": "blocked",
            "security_report": scan_res,
            "steps": [],
            "execution_result": None,
        }
        st_store.save_plan(plan)
        audit_entry = st_store.append_audit(
            event_type="SCAN_BLOCKED",
            actor=actor,
            plan_id=plan_id,
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            payload={"reasons": scan_res["blocked_reasons"], "tainted": scan_res["tainted"]},
        )
        plan["audit_entry"] = audit_entry
        if hasattr(security_telemetry, "record_taint"):
            security_telemetry.record_taint(
                source="zerotrust_orchestrator",
                injection_suspected=True,
                detail="; ".join(scan_res["blocked_reasons"]),
            )
        return plan

    small_model = macos_controller.get_assigned_automation_model(db) if db is not None else DEFAULT_SMALL_MODEL
    complexity, recommended_route, steps = _analyze_complexity_and_steps(
        scan_res["clean_prompt"],
        tainted=scan_res["tainted"],
        attached_files=attached_files,
        small_model=small_model,
        large_model=DEFAULT_LARGE_MODEL,
    )

    plan = {
        "plan_id": plan_id,
        "created_at": time.time(),
        "actor": actor,
        "status": "pending_approval",
        "raw_prompt": prompt,
        "clean_prompt": scan_res["clean_prompt"],
        "tainted": scan_res["tainted"],
        "complexity": complexity,
        "recommended_route": recommended_route,
        "security_report": scan_res,
        "steps": steps,
        "execution_result": None,
    }
    st_store.save_plan(plan)
    audit_entry = st_store.append_audit(
        event_type="PLAN_CREATED",
        actor=actor,
        plan_id=plan_id,
        latency_ms=(time.perf_counter() - t0) * 1000.0,
        payload={
            "complexity": complexity,
            "recommended_route": recommended_route,
            "step_count": len(steps),
            "tainted": scan_res["tainted"],
        },
    )
    plan["audit_entry"] = audit_entry
    return plan


async def approve_and_execute_plan(
    db,
    ollama,
    models,
    handoffs: dict,
    *,
    plan_id: str,
    actor: str = "macOS_WebUI",
    dry_run: bool = False,
    store: OrchestratorStore | None = None,
) -> dict[str, Any]:
    """Executes a user-approved plan across Small Local, Large Local, Antigravity, or macOS Primitives."""
    t0 = time.perf_counter()
    st_store = store or get_orchestrator_store()
    plan = st_store.get_plan(plan_id)
    if not plan:
        raise ValueError(f"Plan '{plan_id}' not found.")
    if plan["status"] == "blocked":
        raise PermissionError("Cannot approve a plan that was blocked by Zero-Trust Security Scanner.")
    if plan["status"] != "pending_approval":
        raise ValueError(f"Plan '{plan_id}' is in status '{plan['status']}', not 'pending_approval'.")

    st_store.append_audit(
        event_type="PLAN_APPROVED",
        actor=actor,
        plan_id=plan_id,
        payload={"dry_run": dry_run, "step_count": len(plan["steps"])},
    )

    step_results: list[dict[str, Any]] = []
    context_prefix = "\n\n".join(plan["security_report"].get("safe_context_blocks") or [])

    for step in plan["steps"]:
        action = step["action"]
        params = step.get("params") or {}
        route = step.get("route")

        # Mandatory Face ID Hardware Gate for red_critical actions or tainted privileged actions
        if step.get("requires_face_id") or action in risk_gate._CRITICAL_ACTIONS:
            gate = risk_gate.evaluate_gate(
                db,
                action=action,
                params=params,
                raw_text=plan["clean_prompt"],
                source="zerotrust_orchestrator",
                created_by=actor,
            )
            if not gate["allowed"]:
                plan["status"] = "awaiting_face_id"
                plan["execution_result"] = {
                    "approval_required": True,
                    "pending_approval": gate["approval"],
                    "completed_steps": step_results,
                    "paused_at_step": step["step_id"],
                }
                st_store.save_plan(plan)
                st_store.append_audit(
                    event_type="FACE_ID_REQUIRED",
                    actor=actor,
                    plan_id=plan_id,
                    latency_ms=(time.perf_counter() - t0) * 1000.0,
                    payload={"step_id": step["step_id"], "action": action, "approval_id": gate["approval"]["id"]},
                )
                return plan

        if dry_run:
            step_results.append(
                {
                    "step_id": step["step_id"],
                    "route": route,
                    "status": "simulated_ok",
                    "output": f"[Dry-Run] Executed {action} via {route} ({step.get('recommended_model')}).",
                }
            )
            continue

        if route in {"small_local", "large_local"}:
            model_name = params.get("model") or step.get("recommended_model") or DEFAULT_SMALL_MODEL
            full_prompt = f"{context_prefix}\n\n{plan['clean_prompt']}".strip() if context_prefix else plan["clean_prompt"]
            try:
                await models.ensure(model_name)
                models.acquire(model_name)
                try:
                    reply = await ollama.chat(
                        model_name,
                        [
                            {"role": "system", "content": untrusted.SYSTEM_RULE},
                            {"role": "user", "content": full_prompt},
                        ],
                        {"temperature": 0.2, "keep_alive": "15m"},
                    )
                finally:
                    models.release(model_name)
                step_results.append({"step_id": step["step_id"], "route": route, "status": "ok", "output": reply})
            except Exception as e:  # noqa: BLE001
                step_results.append({"step_id": step["step_id"], "route": route, "status": "error", "output": str(e)})
        elif route == "antigravity":
            try:
                ag_res = await antigravity_bridge.dispatch_command(
                    db,
                    handoffs,
                    prompt=plan["clean_prompt"],
                    model=str(params.get("model") or "pro"),
                    wait_for_completion=True,
                    timeout_seconds=80.0,
                )
                step_results.append(
                    {
                        "step_id": step["step_id"],
                        "route": route,
                        "status": "ok",
                        "output": ag_res.get("output") or "Dispatched to Antigravity Desktop.",
                    }
                )
            except Exception as e:  # noqa: BLE001
                step_results.append({"step_id": step["step_id"], "route": route, "status": "error", "output": str(e)})
        elif route == "macos_primitive":
            try:
                out = await macos_controller._execute_primitive(
                    db,
                    ollama,
                    models,
                    action,
                    params,
                    risk_source="zerotrust_orchestrator",
                    risk_actor=actor,
                    raw_text=plan["clean_prompt"],
                )
                step_results.append({"step_id": step["step_id"], "route": route, "status": "ok", "output": out})
            except risk_gate.RiskApprovalRequired as req_err:
                plan["status"] = "awaiting_face_id"
                plan["execution_result"] = {
                    "approval_required": True,
                    "pending_approval": req_err.approval,
                    "completed_steps": step_results,
                    "paused_at_step": step["step_id"],
                }
                st_store.save_plan(plan)
                return plan
            except Exception as e:  # noqa: BLE001
                step_results.append({"step_id": step["step_id"], "route": route, "status": "error", "output": str(e)})

    plan["status"] = "executed"
    plan["execution_result"] = {
        "approval_required": False,
        "completed_steps": step_results,
    }
    st_store.save_plan(plan)
    audit_entry = st_store.append_audit(
        event_type="PLAN_COMPLETED",
        actor=actor,
        plan_id=plan_id,
        latency_ms=(time.perf_counter() - t0) * 1000.0,
        payload={"steps_completed": len(step_results)},
    )
    plan["audit_entry"] = audit_entry
    return plan


def reject_plan(
    *,
    plan_id: str,
    reason: str = "User rejected plan",
    actor: str = "macOS_WebUI",
    store: OrchestratorStore | None = None,
) -> dict[str, Any]:
    st_store = store or get_orchestrator_store()
    plan = st_store.get_plan(plan_id)
    if not plan:
        raise ValueError(f"Plan '{plan_id}' not found.")
    plan["status"] = "rejected"
    plan["execution_result"] = {"rejected_reason": reason}
    st_store.save_plan(plan)
    audit_entry = st_store.append_audit(
        event_type="PLAN_REJECTED",
        actor=actor,
        plan_id=plan_id,
        payload={"reason": reason},
    )
    plan["audit_entry"] = audit_entry
    return plan
