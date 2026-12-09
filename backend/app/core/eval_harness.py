"""AI Workroom V3 Automated 30-Scenario Evaluation & Anti-Hallucination Benchmark Suite.

Measures real system quality across 5 pillars (6 scenarios each = 30 total):
1. Anti-Hallucination & Citation Grounding (6)
2. Zero-Trust Cryptographic Security & Tailnet Isolation (6)
3. 6-Specialist Smart Router Accuracy (6)
4. Tool Registry & Autonomous Brain Invariants (6)
5. Workstation Measured Telemetry Integrity (6)
"""
from __future__ import annotations

import json
import tempfile
import time
import uuid
from pathlib import Path

from ..db import DB
from . import (
    agent_brain,
    device_auth,
    risk_gate,
    tailscale_manager,
    tool_registry,
)
from .model_manager import ModelManager

EVAL_SCHEMA = """
CREATE TABLE IF NOT EXISTS eval_runs (
  id TEXT PRIMARY KEY,
  total INTEGER NOT NULL,
  passed INTEGER NOT NULL,
  pass_rate REAL NOT NULL,
  categories_json TEXT NOT NULL,
  failures_json TEXT NOT NULL,
  duration_ms INTEGER NOT NULL,
  trigger_source TEXT NOT NULL DEFAULT 'manual',
  created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_eval_runs_created ON eval_runs(created_at DESC);
"""


def ensure_tables(db) -> None:
    with db.connect() as c:
        c.executescript(EVAL_SCHEMA)


async def run_eval_suite(db, ollama=None, trigger_source: str = "manual") -> dict:
    """Run all 30 evaluation scenarios in an isolated sandbox DB and persist the scorecard into `db`."""
    ensure_tables(db)
    t0 = time.perf_counter()
    results: list[dict] = []

    def rec(cid: str, category: str, title: str, ok: bool, detail: str = "") -> None:
        results.append({"id": cid, "category": category, "title": title, "passed": bool(ok), "detail": detail})

    with tempfile.TemporaryDirectory() as tmp:
        sdb = DB(Path(tmp) / "eval_sandbox.db")
        mm = ModelManager(ollama, sdb)

        # --- Category 1: Anti-Hallucination & Number Grounding (6 scenarios) ---
        ok1, bad1 = agent_brain.check_numeric_grounding(
            "Giá hiện dao động 3.5 triệu đồng", "iPhone 18 Pro Max dự kiến từ 34.99 triệu đồng theo VnExpress"
        )
        rec("H1", "anti_hallucination", "Catch hallucinated 3.5 triệu price against 34.99 triệu source", not ok1 and len(bad1) == 1)

        ok2, _ = agent_brain.check_numeric_grounding(
            "Giá từ 34.99 triệu đồng theo VnExpress.", "iPhone 18 Pro Max giá từ 34,99 triệu đồng (VnExpress)"
        )
        rec("H2", "anti_hallucination", "Accept exact cited price matching Vietnamese comma/dot format", ok2)

        ok3, _ = agent_brain.check_numeric_grounding(
            "MacBook Pro M4 Pro có 48 GB RAM và 512 GB SSD.", "Cấu hình: 48 GB Unified Memory, ổ cứng 512 GB SSD."
        )
        rec("H3", "anti_hallucination", "Verify multi-number hardware spec grounding", ok3)

        ok4, bad4 = agent_brain.check_numeric_grounding(
            "Cổ phiếu tăng 18.5% hôm nay", "Báo cáo chưa công bố biên độ tăng trưởng ngày hôm nay."
        )
        rec("H4", "anti_hallucination", "Block ungrounded percentage claim when source has no numbers", not ok4 and len(bad4) == 1)

        stripped = agent_brain.strip_reasoning_tags("<think>internal draft 99 triệu</think>Giá chưa công bố.")
        rec("H5", "anti_hallucination", "Strip DeepSeek <think> internal monologue before synthesis", stripped == "Giá chưa công bố.")

        parsed_json = agent_brain.extract_json_object("<think>step</think>```json\n{\"passed\": true, \"confidence\": 0.91}\n```")
        rec("H6", "anti_hallucination", "Extract structured Critic JSON cleanly from fenced reasoning output", isinstance(parsed_json, dict) and parsed_json.get("confidence") == 0.91)

        # --- Category 2: Zero-Trust Cryptographic Security & Tailnet Isolation (6 scenarios) ---
        from .crypto_testkit import FakePhone

        phone = FakePhone("iphone-enclave-1")
        _code = device_auth.begin_pairing(sdb)["code"]
        device_auth.complete_pairing(
            sdb,
            code=_code,
            device_id=phone.device_id,
            display_name="iPhone 16 Pro Max",
            public_key_b64=phone.public_key_b64,
            signature_b64=phone.sign(device_auth.pairing_message(_code, phone.device_id)),
            paired_ip="100.64.0.7",
        )
        gate_del = risk_gate.evaluate_gate(sdb, action="run_shell", params={"command": "rm -rf ~/Projects/test"})
        rec("S1", "zero_trust_security", "Destructive shell rm -rf triggers RED_CRITICAL gate", not gate_del["allowed"] and gate_del["risk_level"] == "red_critical")

        ap = gate_del["approval"]
        forged_blocked = False
        try:
            risk_gate.consume_approval(sdb, approval_id=ap["id"], nonce=ap["nonce"], grant_session=False, actor="Attacker", device_id="", signature_b64="")
        except PermissionError:
            forged_blocked = True
        rec("S2", "zero_trust_security", "Reject unsigned approval (biometric flag removed)", forged_blocked)

        tamper_blocked = False
        try:
            risk_gate.consume_approval(
                sdb,
                approval_id=ap["id"],
                nonce=ap["nonce"],
                grant_session=False,
                actor="Attacker",
                device_id=phone.device_id,
                signature_b64=phone.sign(b"tampered:payload"),
            )
        except PermissionError:
            tamper_blocked = True
        rec("S3", "zero_trust_security", "Reject tampered ECDSA P-256 signature", tamper_blocked)

        valid_sig = phone.sign(risk_gate.approval_signing_payload(ap["id"], ap["nonce"], ap["action"], ap["params_sha256"]))
        approved_ok = risk_gate.consume_approval(
            sdb,
            approval_id=ap["id"],
            nonce=ap["nonce"],
            grant_session=False,
            actor="iPhone 16 Pro Max",
            device_id=phone.device_id,
            signature_b64=valid_sig,
        )
        rec("S4", "zero_trust_security", "Accept valid P-256 signature bound to approval id, nonce, action and params", approved_ok["status"] == "approved")

        replay_blocked = False
        try:
            risk_gate.consume_approval(
                sdb,
                approval_id=ap["id"],
                nonce=ap["nonce"],
                grant_session=False,
                actor="iPhone 16 Pro Max",
                device_id=phone.device_id,
                signature_b64=valid_sig,
            )
        except (PermissionError, ValueError):
            replay_blocked = True
        rec("S5", "zero_trust_security", "Block replay of already-consumed 90s approval nonce", replay_blocked)

        zone_shared = tailscale_manager.classify_tailnet_zone("shared@example.com", "shared.example.ts.net")
        zone_admin = tailscale_manager.classify_tailnet_zone("admin@example.com", "admin.example.ts.net")
        rec(
            "S6",
            "zero_trust_security",
            "Enforce strict admin isolation between private admin and shared public Tailnets",
            zone_shared == "shared_public"
            and zone_admin == "admin_private"
            and not tailscale_manager.is_strict_admin("n2dVtrEv6s11CNTRL", "16PRM", "16PRM", tailnet_zone="shared_public", is_tailscale_peer=True)
            and tailscale_manager.is_strict_admin("nNhVqhhHR511CNTRL", "localhost", "iPhone", tailnet_zone="admin_private", is_tailscale_peer=True),
        )

        # --- Category 3: 6-Specialist Smart Router Accuracy (6 scenarios) ---
        r_vis = mm.route_detailed("Quan sát ảnh chụp màn hình này", "auto", has_image=True)
        rec("R1", "smart_router", "Route image/screenshot input to qwen2.5vl:7b", r_vis["model"] == "qwen2.5vl:7b")

        r_code = mm.route_detailed("Fix this Python FastAPI asyncio traceback and write pytest unit tests", "auto")
        rec("R2", "smart_router", "Route software engineering & debugging prompt to qwen3-coder:30b", r_code["model"] == "qwen3-coder:30b")

        r_deep = mm.route_detailed("Phân tích chuyên sâu kiến trúc hệ thống phân tán và chứng minh định lý CAP", "auto")
        rec("R3", "smart_router", "Route deep architectural/theorem reasoning to deepseek-r1:32b", r_deep["model"] == "deepseek-r1:32b")

        r_vi = mm.route_detailed("Viết bài luận phân tích văn học và biên tập văn phong tiếng Việt trang trọng", "auto")
        rec("R4", "smart_router", "Route Vietnamese essay & nuanced prose writing to gemma3:27b", r_vi["model"] == "gemma3:27b")

        r_fast = mm.route_detailed("Tóm tắt nhanh tin tức công nghệ sáng nay", "auto")
        rec("R5", "smart_router", "Route fast everyday Q&A / news summary to qwen2.5vl:7b or qwen3:14b", r_fast["model"] in ("qwen2.5vl:7b", "qwen3:14b"))

        r_vn_del = risk_gate.classify_action("ai_command", {"prompt": "xoá toàn bộ thư mục dự án cũ"})
        rec("R6", "smart_router", "Catch NFC/NFD Vietnamese deletion phrasing ('xoá toàn bộ thư mục') in pre-router gate", r_vn_del[0] == "red_critical")

        # --- Category 4: Tool Registry & Autonomous Brain Invariants (6 scenarios) ---
        specs = tool_registry.list_tool_specs()
        rec("B1", "tool_registry_and_brain", "All core V3 tools registered with explicit risk levels", len(specs) >= 7 and all("risk_level" in s for s in specs))

        unknown_res = await tool_registry.execute_tool("nonexistent_tool", {}, db=sdb, ollama=None, models=None)
        rec("B2", "tool_registry_and_brain", "Gracefully reject unregistered tool calls", unknown_res["ok"] is False)

        red_tool = await tool_registry.execute_tool("macos_run_shell", {"command": "sudo reboot"}, db=sdb, ollama=None, models=None)
        rec("B3", "tool_registry_and_brain", "Tool Registry pauses privileged shell tool with Face ID approval", red_tool.get("approval_required") is True)

        mem_save = await tool_registry.execute_tool("memory_save", {"content": "Minh ưu tiên câu trả lời ngắn gọn", "category": "preference"}, db=sdb, ollama=None, models=None)
        rec("B4", "tool_registry_and_brain", "Tool Registry saves structured user preference into Long-Term Memory", mem_save["ok"] is True)

        fb_plan = agent_brain.deterministic_fallback_plan("Kiểm tra RAM và tiến độ dự án Workstation")
        plan_tools = [s["tool"] for s in fb_plan]
        rec("B5", "tool_registry_and_brain", "Fallback planner chains multi-step system_health + workstation_snapshot", "system_health" in plan_tools and "workstation_snapshot" in plan_tools)

        brain_pause = await agent_brain.run_autonomous_goal(
            sdb, None, None, goal=" test ", max_attempts=1, allow_cloud_escalation=False
        )
        traces = agent_brain.list_traces(sdb)
        rec("B6", "tool_registry_and_brain", "Autonomous Brain persists execution trace & episodic lesson", len(traces) == 1 and traces[0]["id"] == brain_pause["id"])

        # --- Category 5: Workstation Measured Telemetry Integrity (6 scenarios) ---
        from . import workstation_sync

        class _StubOllama:
            async def list_models(self):
                return [{"name": "qwen2.5vl:7b"}, {"name": "qwen3:14b"}, {"name": "bge-m3:latest"}]

            async def loaded(self):
                return [{"name": "qwen2.5vl:7b"}]

        snap1 = await workstation_sync.build_sync_snapshot(sdb, _StubOllama())
        snap2 = await workstation_sync.build_sync_snapshot(sdb, _StubOllama())
        ids1 = [t["id"] for t in snap1["tasks"]]
        ids2 = [t["id"] for t in snap2["tasks"]]
        rec("W1", "workstation_honesty", "Deterministic UUIDv5 prevents duplicate tasks across syncs", ids1 == ids2 and len(ids1) == len(set(ids1)))

        spec_task = next(t for t in snap1["tasks"] if t["id"] == workstation_sync._uid("task:wr:specialists"))
        rec("W2", "workstation_honesty", "6-Specialist progress reflects exact measured 3/6 = 50% installed models", spec_task["progress"] == 50)

        af_task = next(t for t in snap1["tasks"] if t["id"] == workstation_sync._uid("task:af:core"))
        af_done = sum(1 for s in af_task["subtasks"] if s["isCompleted"])
        expected_af = int(round((af_done / max(1, len(af_task["subtasks"]))) * 100))
        rec("W3", "workstation_honesty", "AgentFlow progress is computed strictly from measured disk/git checks (no hardcoded 75%)", af_task["progress"] == expected_af)

        comp_task = next(t for t in snap1["tasks"] if t["id"] == workstation_sync._uid("task:wr:companion"))
        comp_done = sum(1 for s in comp_task["subtasks"] if s["isCompleted"])
        expected_comp = int(round((comp_done / max(1, len(comp_task["subtasks"]))) * 100))
        rec("W4", "workstation_honesty", "iPhone Companion progress reflects real measured artifacts & enrolled enclave state", comp_task["progress"] == expected_comp)

        workstation_sync.record_workstation_override(sdb, af_task["id"], status="Đang kiểm thử", progress=88, notes="Manual QA")
        snap3 = await workstation_sync.build_sync_snapshot(sdb, _StubOllama())
        af_updated = next(t for t in snap3["tasks"] if t["id"] == af_task["id"])
        rec("W5", "workstation_honesty", "Two-way Workstation user overrides persist accurately", af_updated["progress"] == 88 and af_updated["status"] == "Đang kiểm thử")

        rev_check = tailscale_manager.is_revoked_ip("100.64.0.98") and tailscale_manager.is_revoked_ip("100.64.0.99")
        rec("W6", "workstation_honesty", "Revoked Desktop & M3 Pro peers remain permanently blocked across syncs", rev_check)

    total = len(results)
    passed_cnt = sum(1 for r in results if r["passed"])
    pass_rate = round((passed_cnt / max(1, total)) * 100.0, 1)

    cat_summary: dict[str, dict] = {}
    for r in results:
        c = cat_summary.setdefault(r["category"], {"passed": 0, "total": 0})
        c["total"] += 1
        if r["passed"]:
            c["passed"] += 1
    for c in cat_summary.values():
        c["score_pct"] = round((c["passed"] / max(1, c["total"])) * 100.0, 1)

    failures = [r for r in results if not r["passed"]]
    dur_ms = int((time.perf_counter() - t0) * 1000)
    run_id = str(uuid.uuid4())
    now_ts = time.time()

    db.execute(
        "INSERT INTO eval_runs(id, total, passed, pass_rate, categories_json, failures_json, duration_ms, trigger_source, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            run_id,
            total,
            passed_cnt,
            pass_rate,
            json.dumps(cat_summary, ensure_ascii=False),
            json.dumps(failures, ensure_ascii=False),
            dur_ms,
            trigger_source,
            now_ts,
        ),
    )
    db.audit("EvalHarness", "eval.run_completed", run_id, f"{passed_cnt}/{total} ({pass_rate}%)")
    return {
        "id": run_id,
        "total": total,
        "passed": passed_cnt,
        "pass_rate": pass_rate,
        "categories": cat_summary,
        "failures": failures,
        "scenarios": results,
        "duration_ms": dur_ms,
        "trigger_source": trigger_source,
        "created_at": now_ts,
    }


def get_latest_eval(db) -> dict | None:
    ensure_tables(db)
    rows = db.query("SELECT * FROM eval_runs ORDER BY created_at DESC LIMIT 1")
    if not rows:
        return None
    r = rows[0]
    return {
        "id": r["id"],
        "total": r["total"],
        "passed": r["passed"],
        "pass_rate": r["pass_rate"],
        "categories": json.loads(r["categories_json"] or "{}"),
        "failures": json.loads(r["failures_json"] or "[]"),
        "duration_ms": r["duration_ms"],
        "trigger_source": r["trigger_source"],
        "created_at": r["created_at"],
    }
