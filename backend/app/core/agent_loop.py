"""Observation-driven ReAct Agent Loop (V3.1).
The model observes each tool output before choosing the next step, caches duplicate calls,
tracks external-content taint, repairs ungrounded numbers once without re-running tools,
and upper-bounds confidence with deterministic signals.
"""
from __future__ import annotations

import hashlib
import json
import time
from typing import Awaitable, Callable

from . import grounding, untrusted

LLM = Callable[[list[dict]], Awaitable[str]]
Execute = Callable[[str, dict, bool], Awaitable[dict]]

TURN_SCHEMA = {
    "type": "object",
    "properties": {
        "thought": {"type": "string"},
        "action": {
            "type": "object",
            "properties": {"tool": {"type": "string"}, "args": {"type": "object"}},
            "required": ["tool"],
        },
        "final": {
            "type": "object",
            "properties": {"answer": {"type": "string"}, "confidence": {"type": "number"}},
            "required": ["answer"],
        },
    },
}


def calibrate_confidence(
    model_conf,
    *,
    grounded: bool,
    tools_ok: int,
    tools_total: int,
    stalled: bool = False,
    truncated: bool = False,
) -> float:
    try:
        c = max(0.0, min(1.0, float(model_conf)))
    except (TypeError, ValueError):
        c = 0.5
    if tools_total:
        c *= 0.5 + 0.5 * (tools_ok / tools_total)
    if not grounded:
        c = min(c, 0.35)
    if stalled or truncated:
        c = min(c, 0.5)
    return round(c, 3)


def system_prompt(tool_specs: list[dict], lessons: str = "") -> str:
    return (
        "You are the AI Workroom agent. Work in turns. On each turn reply with ONE JSON object and nothing else:\n"
        '  {"thought": "<short>", "action": {"tool": "<name>", "args": {...}}}   to use a tool, or\n'
        '  {"final": {"answer": "<Vietnamese, concise>", "confidence": 0.0-1.0}}  when you can answer.\n'
        "Use only facts present in tool observations; never invent prices, percentages, dates or numbers.\n"
        "If the evidence is missing or insufficient, say so in the answer and lower the confidence.\n"
        f"{untrusted.SYSTEM_RULE}\n"
        f"Tools: {json.dumps(tool_specs, ensure_ascii=False)}\n"
        f"Lessons from earlier failures:\n{lessons or 'none'}"
    )


def _key(tool: str, args: dict) -> str:
    return hashlib.sha256(f"{tool}:{json.dumps(args, sort_keys=True, ensure_ascii=False)}".encode()).hexdigest()


async def run_react(
    llm: LLM,
    execute: Execute,
    *,
    goal: str,
    tool_specs: list[dict],
    tool_meta: dict[str, dict],
    extract_json: Callable[[str], object],
    lessons: str = "",
    max_steps: int = 6,
    max_obs_chars: int = 1800,
) -> dict:
    t0 = time.perf_counter()
    messages = [
        {"role": "system", "content": system_prompt(tool_specs, lessons)},
        {"role": "user", "content": f"Goal: {goal}"},
    ]
    steps: list[dict] = []
    seen: dict[str, dict] = {}
    evidence: list[str] = []
    tainted = injection_seen = stalled = truncated = False
    bad_turns = dups = turns = 0
    final: dict | None = None

    def done(status: str, answer: str = "", conf=0.0, grounded=True, bad=None, extra=None) -> dict:
        ok = sum(1 for s in steps if s["ok"])
        return {
            "status": status,
            "answer": answer,
            "grounded": grounded,
            "ungrounded": bad or [],
            "confidence": calibrate_confidence(
                conf, grounded=grounded, tools_ok=ok, tools_total=len(steps), stalled=stalled, truncated=truncated
            ),
            "steps": steps,
            "tainted": tainted,
            "injection_suspected": injection_seen,
            "turns": turns,
            "duration_ms": int((time.perf_counter() - t0) * 1000),
            **(extra or {}),
        }

    for _ in range(max_steps + 1):
        turns += 1
        force_final = turns > max_steps
        if force_final:
            truncated = True
            messages.append({
                "role": "user",
                "content": 'Step budget exhausted. Return {"final": ...} NOW using only the evidence so far and state what is missing.',
            })
        raw = await llm(messages)
        obj = extract_json(raw)
        if not isinstance(obj, dict):
            bad_turns += 1
            if bad_turns >= 2:
                return done("llm_unusable", "Mô hình không trả về JSON hợp lệ; không có kết luận đáng tin cậy.", 0.0)
            messages += [
                {"role": "assistant", "content": str(raw)[:600]},
                {"role": "user", "content": "Reply with ONE valid JSON object as specified."},
            ]
            continue
        if isinstance(obj.get("final"), dict) and str(obj["final"].get("answer", "")).strip():
            final = obj["final"]
            break
        act = obj.get("action")
        if force_final or not isinstance(act, dict) or not act.get("tool"):
            bad_turns += 1
            if bad_turns >= 2 or force_final:
                return done("llm_unusable", "Không thu được câu trả lời cuối hợp lệ.", 0.0)
            messages += [
                {"role": "assistant", "content": str(raw)[:600]},
                {"role": "user", "content": "Provide either an action or a final answer."},
            ]
            continue

        tool, args = str(act["tool"]).strip(), act.get("args") if isinstance(act.get("args"), dict) else {}
        k = _key(tool, args)
        messages.append({"role": "assistant", "content": json.dumps(obj, ensure_ascii=False)[:800]})
        if k in seen:
            dups += 1
            if dups >= 2:
                stalled = True
                messages.append({"role": "user", "content": 'Repeated call blocked. Finish with {"final": ...} now.'})
                continue
            messages.append({"role": "user", "content": "That exact call already ran; its result is above and will not change. Use it or finish."})
            continue

        res = await execute(tool, args, tainted)
        steps.append({
            "step": len(steps) + 1,
            "tool": tool,
            "args": args,
            "ok": bool(res.get("ok")),
            "risk_level": res.get("risk_level"),
            "latency_ms": res.get("latency_ms", 0),
            "output": str(res.get("output", ""))[:2400],
        })
        if res.get("approval_required"):
            return done(
                "awaiting_approval",
                f"🔐 Tạm dừng ở bước {len(steps)} (`{tool}`) chờ bạn phê duyệt.",
                0.5,
                extra={"pending_approval": res.get("pending_approval")},
            )
        seen[k] = res
        out = str(res.get("output", ""))
        evidence.append(f"[{tool}] {out}")
        injection_seen = injection_seen or untrusted.looks_like_injection(out)
        if tool_meta.get(tool, {}).get("external"):
            tainted = True
            try:
                from . import security_telemetry

                security_telemetry.record_taint(source=tool, injection_suspected=injection_seen)
            except Exception:  # noqa: BLE001
                pass
        messages.append({
            "role": "user",
            "content": f"Observation from {tool} (ok={bool(res.get('ok'))}):\n{untrusted.wrap(tool, out, max_obs_chars)}\nChoose the next action or finish.",
        })

    if final is None:
        return done("llm_unusable", "Không thu được câu trả lời cuối.", 0.0)

    answer, model_conf = str(final["answer"]).strip(), final.get("confidence", 0.5)
    blob = "\n\n".join(evidence)
    ok, bad = grounding.check_numeric_grounding(answer, blob) if blob else (True, [])
    if not ok:
        turns += 1
        messages += [
            {"role": "assistant", "content": json.dumps({"final": final}, ensure_ascii=False)[:800]},
            {"role": "user", "content": f"These numbers are NOT in the evidence: {', '.join(bad)}. Rewrite the final answer using only evidence, or remove them."},
        ]
        obj2 = extract_json(await llm(messages))
        if isinstance(obj2, dict) and isinstance(obj2.get("final"), dict) and str(obj2["final"].get("answer", "")).strip():
            answer, model_conf = str(obj2["final"]["answer"]).strip(), obj2["final"].get("confidence", model_conf)
            ok, bad = grounding.check_numeric_grounding(answer, blob)
    if not ok:
        try:
            from . import security_telemetry

            security_telemetry.record_grounding(passed=False, ungrounded=bad)
        except Exception:  # noqa: BLE001
            pass
        return done("needs_review", f"{answer}\n\n⚠️ Chưa chứng thực được các số liệu: {', '.join(bad)}", model_conf, False, bad)
    if blob:
        try:
            from . import security_telemetry

            security_telemetry.record_grounding(passed=True)
        except Exception:  # noqa: BLE001
            pass
    return done("incomplete" if (truncated or stalled) else "completed", answer, model_conf, True, [])
