"""AI Workroom V3 Autonomous Brain: Planner → Executor → Critic Loop with Self-Correction,
Grounded Number Verification, Episodic Lesson Memory, and Smart Cloud Escalation.
"""
from __future__ import annotations

import json
import re
import time
import uuid

from . import agent_loop, cloud_privacy, grounding, memory_store, tool_registry

TRACE_SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_traces (
  id TEXT PRIMARY KEY,
  goal TEXT NOT NULL,
  status TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 1,
  confidence REAL NOT NULL DEFAULT 0.0,
  escalated INTEGER NOT NULL DEFAULT 0,
  escalated_to TEXT,
  answer TEXT NOT NULL,
  critique TEXT NOT NULL DEFAULT '',
  steps_json TEXT NOT NULL,
  duration_ms INTEGER NOT NULL DEFAULT 0,
  created_by TEXT NOT NULL DEFAULT 'Local',
  created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_agent_traces_created ON agent_traces(created_at DESC);
"""

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_JSON_BLOCK_RE = re.compile(r"(\{.*\}|\[.*\])", re.DOTALL)
_NUM_TOKEN_RE = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:triệu|tỷ|nghìn|ngàn|usd|\$|%|gb|tb|đồng|vnd)(?=\s|[.,;:!?)}\]]|$)",
    re.IGNORECASE,
)


def ensure_tables(db) -> None:
    with db.connect() as c:
        c.executescript(TRACE_SCHEMA)


def strip_reasoning_tags(raw: str) -> str:
    return _THINK_RE.sub("", raw or "").strip()


def extract_json_object(raw: str) -> dict | list | None:
    cleaned = strip_reasoning_tags(raw)
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned.strip(), flags=re.IGNORECASE)
    try:
        return json.loads(cleaned)
    except Exception:  # noqa: BLE001
        m = _JSON_BLOCK_RE.search(cleaned)
        if m:
            try:
                return json.loads(m.group(1))
            except Exception:  # noqa: BLE001
                return None
    return None


def check_numeric_grounding(answer: str, evidence_blob: str) -> tuple[bool, list[str]]:
    """Value-based numeric grounding verification (delegates to grounding.py)."""
    return grounding.check_numeric_grounding(answer, evidence_blob)


def deterministic_fallback_plan(goal: str) -> list[dict]:
    """Fast heuristic plan when LLM JSON output is unavailable or malformed."""
    g_low = (goal or "").lower()
    steps: list[dict] = []
    if any(k in g_low for k in ("gia hạn", "giấy phép", "chứng chỉ", "7 ngày", "renew")):
        steps.append({"tool": "renew_ios_license", "args": {}, "why": "Re-sign and reinstall iOS apps onto iPhone 16 Pro Max"})
    if any(k in g_low for k in ("ram", "ssd", "nhiệt", "hệ thống", "health", "model đang chạy", "tailscale")):
        steps.append({"tool": "system_health", "args": {}, "why": "Inspect live MacBook Pro hardware & network telemetry"})
    if any(k in g_low for k in ("tiến độ", "dự án", "workstation", "task")):
        steps.append({"tool": "workstation_snapshot", "args": {}, "why": "Read measured project & task telemetry"})
    if any(k in g_low for k in ("nhớ", "memory", "ký ức", "thói quen", "ghi chú trước")):
        steps.append({"tool": "memory_recall", "args": {"query": goal[:120], "limit": 5}, "why": "Recall relevant Long-Term Memory"})
    if any(k in g_low for k in ("giá", "tin tức", "mới nhất", "hôm nay", "search", "tìm", "ra mắt", "x.com", "facebook")):
        steps.append({"tool": "web_search", "args": {"query": goal[:180], "source": "all"}, "why": "Fetch cited web sources"})
    if not steps:
        steps.append({"tool": "memory_recall", "args": {"query": goal[:120], "limit": 4}, "why": "Check personal context before answering"})
    return steps[:4]


async def _call_local_llm(ollama, models, model_tag: str, system_prompt: str, user_prompt: str) -> str:
    if not ollama:
        return ""
    chosen = model_tag
    if models:
        try:
            installed = {m["name"] for m in await ollama.list_models()}
            if chosen not in installed:
                for alt in ("qwen3:14b", "gemma3:27b", "qwen2.5vl:7b"):
                    if alt in installed:
                        chosen = alt
                        break
            await models.load(chosen)
        except Exception:  # noqa: BLE001
            pass
    res = await ollama.chat(
        chosen,
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        options={"temperature": 0.15, "num_predict": 650},
    )
    msg = (res or {}).get("message") or {}
    return strip_reasoning_tags(str(msg.get("content") or ""))


async def _chat_json(
    ollama,
    models,
    model_tag: str,
    messages: list[dict],
    *,
    schema: dict | None = None,
    queue=None,
) -> str:
    if not ollama:
        return ""

    async def _run() -> str:
        chosen = model_tag
        if models:
            try:
                installed = {m["name"] for m in await ollama.list_models()}
                if chosen not in installed:
                    for alt in ("qwen3:14b", "gemma3:27b", "qwen2.5vl:7b"):
                        if alt in installed:
                            chosen = alt
                            break
                await models.load(chosen)
            except Exception:  # noqa: BLE001
                pass
        kwargs: dict = {"options": {"temperature": 0.15, "num_predict": 1536}}
        if schema is not None:
            kwargs["format"] = schema
        try:
            res = await ollama.chat(chosen, messages, **kwargs)
        except TypeError:
            res = await ollama.chat(chosen, messages, options={"temperature": 0.15, "num_predict": 1536})
        msg = (res or {}).get("message") or {}
        return strip_reasoning_tags(str(msg.get("content") or ""))

    if queue is not None:
        return await queue.run(_run, job_type="agent_brain")
    return await _run()


async def run_autonomous_goal(
    db,
    ollama,
    models,
    *,
    goal: str,
    max_attempts: int = 2,
    allow_cloud_escalation: bool = False,
    actor: str = "Admin",
    queue=None,
) -> dict:
    """Execute observation-driven ReAct loop with taint tracking, grounding repair,
    opt-in privacy-redacted cloud escalation, and failure-only episodic lessons.
    """
    ensure_tables(db)
    t0 = time.perf_counter()
    trace_id = str(uuid.uuid4())
    clean_goal = (goal or "").strip()
    if not clean_goal:
        raise ValueError("Goal cannot be empty.")

    past_lessons = await memory_store.semantic_search_memories(
        db, ollama, clean_goal, limit=3, category="agent_lesson"
    )
    lessons_txt = "\n".join(f"- {m['content']}" for m in past_lessons)

    async def _llm_turn(messages: list[dict]) -> str:
        return await _chat_json(
            ollama, models, "qwen3:14b", messages, schema=agent_loop.TURN_SCHEMA, queue=queue
        )

    async def _exec_tool(name: str, args: dict, taint: bool) -> dict:
        return await tool_registry.execute_tool(
            name, args, db=db, ollama=ollama, models=models, actor=actor, tainted=taint
        )

    max_turns = max(3, min(8, 3 + max_attempts * 2))
    loop_res = await agent_loop.run_react(
        _llm_turn,
        _exec_tool,
        goal=clean_goal,
        tool_specs=tool_registry.list_tool_specs(),
        tool_meta=tool_registry.tool_meta(),
        extract_json=extract_json_object,
        lessons=lessons_txt,
        max_steps=max_turns,
    )

    status_str = loop_res["status"]
    final_answer = loop_res["answer"]
    confidence = float(loop_res["confidence"])
    critique_feedback = str(loop_res.get("critique") or ("Ungrounded numbers" if not loop_res.get("grounded", True) else ""))
    all_step_traces = list(loop_res.get("steps") or [])
    attempts = int(loop_res.get("turns") or 1)
    escalated = False
    escalated_to: str | None = None

    if status_str == "awaiting_approval":
        dur = int((time.perf_counter() - t0) * 1000)
        _save_trace(
            db, trace_id, clean_goal, "awaiting_approval", attempts, 0.5,
            False, None, final_answer, critique_feedback, all_step_traces, dur, actor,
        )
        return {
            "id": trace_id,
            "status": "awaiting_approval",
            "attempts": attempts,
            "confidence": 0.5,
            "escalated": False,
            "escalated_to": None,
            "answer": final_answer,
            "critique": critique_feedback,
            "steps": all_step_traces,
            "pending_approval": loop_res.get("pending_approval"),
            "duration_ms": dur,
        }

    passed = status_str == "completed" and confidence >= 0.58

    # Opt-in privacy-redacted cloud escalation ONLY when explicitly authorised
    if (not passed or confidence < 0.58) and allow_cloud_escalation:
        escalated = True
        try:
            from ..api import legacy as legacy_api

            gem_key = legacy_api.gemini_key()
            if gem_key:
                escalated_to = "gemini-cloud"
                gem_prompt = cloud_privacy.build_prompt(clean_goal, all_step_traces)
                gem_text = await legacy_api.gemini_chat("gemini-3.5-flash-lite", gem_prompt)
                if gem_text:
                    final_answer = (
                        f"{gem_text.strip()}\n\n"
                        f"*(⚡ Tự động leo thang lên Gemini Cloud (đã lọc PII) do độ tin cậy local {confidence:.0%})*"
                    )
                    confidence = 0.85
                    passed = True
                    status_str = "completed"
            else:
                escalated_to = "antigravity-handoff"
        except Exception:  # noqa: BLE001
            escalated_to = "antigravity-handoff"

    # Failure-only episodic lessons (stop polluting LTM with routine passes)
    if not passed:
        lesson_summary = (
            f"[Lesson] Goal '{clean_goal[:80]}' -> NEEDS_REVIEW "
            f"(tools: {', '.join(s['tool'] for s in all_step_traces)}, "
            f"conf={confidence:.2f}, reason={critique_feedback[:160]})"
        )
        memory_store.add_memory(db, content=lesson_summary, category="agent_lesson", source="agent_brain")

    memory_store.save_checkpoint(
        db,
        checkpoint_id=trace_id,
        mission_name="agent_brain",
        step_index=len(all_step_traces),
        total_steps=max(1, len(all_step_traces)),
        status="completed" if passed else "low_confidence",
        state={"goal": clean_goal, "confidence": confidence, "escalated": escalated},
    )

    dur = int((time.perf_counter() - t0) * 1000)
    final_status = "completed" if passed else "escalated_review"
    _save_trace(
        db,
        trace_id,
        clean_goal,
        final_status,
        attempts,
        confidence,
        escalated,
        escalated_to,
        final_answer,
        critique_feedback,
        all_step_traces,
        dur,
        actor,
    )
    return {
        "id": trace_id,
        "status": final_status,
        "attempts": attempts,
        "confidence": round(confidence, 3),
        "escalated": escalated,
        "escalated_to": escalated_to,
        "answer": final_answer,
        "critique": critique_feedback,
        "steps": all_step_traces,
        "duration_ms": dur,
    }


def _save_trace(
    db,
    trace_id: str,
    goal: str,
    status: str,
    attempts: int,
    confidence: float,
    escalated: bool,
    escalated_to: str | None,
    answer: str,
    critique: str,
    steps: list[dict],
    duration_ms: int,
    actor: str,
) -> None:
    ensure_tables(db)
    db.execute(
        "INSERT INTO agent_traces(id, goal, status, attempts, confidence, escalated, escalated_to, answer, critique, steps_json, duration_ms, created_by, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            trace_id,
            goal[:500],
            status,
            attempts,
            float(confidence),
            1 if escalated else 0,
            escalated_to,
            answer[:6000],
            critique[:1000],
            json.dumps(steps, ensure_ascii=False),
            duration_ms,
            actor,
            time.time(),
        ),
    )


def list_traces(db, limit: int = 20) -> list[dict]:
    ensure_tables(db)
    rows = db.query("SELECT * FROM agent_traces ORDER BY created_at DESC LIMIT ?", (max(1, min(limit, 50)),))
    out: list[dict] = []
    for r in rows:
        try:
            steps = json.loads(r["steps_json"] or "[]")
        except Exception:  # noqa: BLE001
            steps = []
        out.append({
            "id": r["id"],
            "goal": r["goal"],
            "status": r["status"],
            "attempts": r["attempts"],
            "confidence": r["confidence"],
            "escalated": bool(r["escalated"]),
            "escalated_to": r["escalated_to"],
            "answer": r["answer"],
            "critique": r["critique"],
            "steps": steps,
            "duration_ms": r["duration_ms"],
            "created_by": r["created_by"],
            "created_at": r["created_at"],
        })
    return out
