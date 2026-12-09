"""Unified Risk-Annotated Tool Registry for AI Workroom V3 Autonomous Brain.

Every tool explicitly declares its input schema, description, and baseline `risk_level`,
and passes through `risk_gate.evaluate_gate()` before execution.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass

from . import (
    macos_controller,
    memory_manager,
    memory_store,
    risk_gate,
    tailscale_manager,
    web_research,
)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    risk_level: str  # 'green' | 'yellow' | 'red_antigravity' | 'red_critical' | 'dynamic'
    parameters: dict


TOOLS: dict[str, ToolSpec] = {
    "system_health": ToolSpec(
        name="system_health",
        description="Read live MacBook Pro M4 Pro Unified Memory (48GB), SSD free space, loaded Ollama models, and Tailscale zone.",
        risk_level="green",
        parameters={},
    ),
    "web_search": ToolSpec(
        name="web_search",
        description="Search real-time Google / X / Facebook news & prices with strict source citation verification.",
        risk_level="green",
        parameters={"query": "string", "source": "all|google|x|facebook"},
    ),
    "memory_recall": ToolSpec(
        name="memory_recall",
        description="Semantic bge-m3 vector & keyword search across Long-Term Memory and past agent lessons.",
        risk_level="green",
        parameters={"query": "string", "limit": "integer (default 5)"},
    ),
    "memory_save": ToolSpec(
        name="memory_save",
        description="Persist an important verified fact, preference, or project note into Long-Term Memory.",
        risk_level="yellow",
        parameters={"content": "string", "category": "preference|project|fact|agent_lesson"},
    ),
    "macos_open_app": ToolSpec(
        name="macos_open_app",
        description="Launch or focus a safe macOS application (e.g. Safari, Xcode, Notes, Calendar).",
        risk_level="green",
        parameters={"app": "string"},
    ),
    "macos_run_shell": ToolSpec(
        name="macos_run_shell",
        description="Execute a macOS shell command (read-only diagnostics run immediately; build/destructive commands trigger Face ID Risk Gate).",
        risk_level="dynamic",
        parameters={"command": "string"},
    ),
    "workstation_snapshot": ToolSpec(
        name="workstation_snapshot",
        description="Read measured project & task progress from Workstation live telemetry.",
        risk_level="green",
        parameters={},
    ),
    "renew_ios_license": ToolSpec(
        name="renew_ios_license",
        description="Re-sign and reinstall AI Workroom & Workstation onto iPhone 16 Pro Max to reset Apple's 7-day Personal Team provisioning license.",
        risk_level="green",
        parameters={"check_only": "boolean (optional, default false)"},
    ),
}


def list_tool_specs() -> list[dict]:
    return [
        {
            "name": t.name,
            "description": t.description,
            "risk_level": t.risk_level,
            "parameters": t.parameters,
        }
        for t in TOOLS.values()
    ]


_TOOL_FLAGS = {
    "web_search": {"external": True},
    "memory_recall": {"external": True},
    "memory_save": {"side_effects": True},
    "macos_open_app": {"side_effects": True},
    "macos_run_shell": {"side_effects": True},
}


def tool_meta() -> dict[str, dict]:
    return {
        n: {"external": bool(_TOOL_FLAGS.get(n, {}).get("external")), "side_effects": bool(_TOOL_FLAGS.get(n, {}).get("side_effects"))}
        for n in TOOLS
    }


async def execute_tool(
    name: str,
    args: dict | None,
    *,
    db,
    ollama,
    models,
    actor: str = "AgentBrain",
    tainted: bool = False,
) -> dict:
    """Execute a registered tool with Risk Gate enforcement and millisecond latency telemetry."""
    t0 = time.perf_counter()
    prm = args if isinstance(args, dict) else {}
    spec = TOOLS.get((name or "").strip())
    if not spec:
        return {
            "ok": False,
            "tool": name,
            "risk_level": "unknown",
            "latency_ms": 0,
            "output": f"Unknown tool '{name}'. Available tools: {', '.join(TOOLS.keys())}",
        }

    # Map tool name to Risk Gate action for unified Zero-Trust evaluation
    gate_action = {
        "macos_run_shell": "run_shell",
        "macos_open_app": "open_app",
        "memory_save": "save_file",
    }.get(spec.name, spec.name)

    # TAINT GATE: after reading untrusted external content, shell/app tools require signed approval
    if tainted and spec.name in ("macos_open_app", "macos_run_shell"):
        exec_params = {"command": str(prm.get("command") or "")} if gate_action == "run_shell" else {"app": str(prm.get("app") or "Finder")}
        approval = risk_gate.create_pending_approval(
            db,
            risk_level="red_critical",
            action=gate_action,
            title=f"{spec.name}: requested after reading untrusted external content",
            summary=json.dumps(exec_params, ensure_ascii=False)[:600],
            params=exec_params,
            source="agent_brain:tainted",
            created_by=actor,
        )
        return {
            "ok": False,
            "tool": spec.name,
            "risk_level": "red_critical",
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "approval_required": True,
            "pending_approval": approval,
            "output": "Paused: this run read untrusted external content, so side-effect tools require signed Face ID approval.",
        }

    gate = risk_gate.evaluate_gate(
        db,
        action=gate_action,
        params=prm,
        raw_text=json.dumps(prm, ensure_ascii=False),
        source="agent_brain",
        created_by=actor,
    )
    if not gate["allowed"]:
        return {
            "ok": False,
            "tool": spec.name,
            "risk_level": gate["risk_level"],
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "approval_required": True,
            "pending_approval": gate["approval"],
            "output": f"Paused by Zero-Trust Risk Gate ({gate['risk_level']}): {gate['approval']['title']}",
        }

    try:
        if spec.name == "system_health":
            mem = memory_manager.memory()
            disk = memory_manager.storage("/")
            loaded = [m["name"] for m in await ollama.loaded()] if ollama else []
            ts = tailscale_manager.get_status(db)
            out = (
                f"RAM Used: {mem.get('used_gb', '?')}/{mem.get('total_gb', 48)} GB ({mem.get('percent_used', '?')}%) · "
                f"SSD Free: {disk.get('free_gb', '?')} GB · "
                f"Loaded Models: {', '.join(loaded) or 'none'} · "
                f"Tailnet: {ts.get('tailnet_name') or 'offline'} ({ts.get('tailnet_zone')})"
            )
        elif spec.name == "web_search":
            q = str(prm.get("query") or "").strip()
            src = str(prm.get("source") or "all").lower()
            if src not in ("all", "google", "x", "facebook"):
                src = "all"
            res = await web_research.search_and_synthesize(
                db, ollama, models, query=q, source=src, actor=actor
            )
            cites = [f"[{s['publisher']}]({s['url']})" for s in (res.get("sources") or [])[:4]]
            out = f"{res.get('summary', '')}\nSources: {', '.join(cites) if cites else 'none'}"
        elif spec.name == "memory_recall":
            q = str(prm.get("query") or "").strip()
            lim = max(1, min(10, int(prm.get("limit") or 5)))
            hits = await memory_store.semantic_search_memories(db, ollama, q, limit=lim)
            if not hits:
                out = "No matching memories found."
            else:
                out = "\n".join(f"- [{h['category']}] {h['content']}" for h in hits)
        elif spec.name == "memory_save":
            content = str(prm.get("content") or "").strip()
            cat = str(prm.get("category") or "fact").strip()
            if tainted:
                saved = memory_store.add_memory(db, content=content, category="quarantine", source="agent_brain:tainted")
                out = f"Saved to QUARANTINE ({saved['id'][:8]}): excluded from recall until reviewed."
            else:
                saved = memory_store.add_memory(db, content=content, category=cat, source="agent_brain")
                out = f"Saved memory ({saved['id'][:8]}): {saved['content']}"
        elif spec.name == "macos_open_app":
            app_name = str(prm.get("app") or "Finder").strip()
            out = await macos_controller._execute_primitive(
                db, ollama, models, "open_app", {"app": app_name}, bypass_risk_gate=True, risk_actor=actor
            )
        elif spec.name == "macos_run_shell":
            cmd = str(prm.get("command") or "").strip()
            out = await macos_controller._execute_primitive(
                db, ollama, models, "run_shell", {"command": cmd}, bypass_risk_gate=True, risk_actor=actor
            )
        elif spec.name == "workstation_snapshot":
            from . import workstation_sync

            snap = await workstation_sync.build_sync_snapshot(db, ollama)
            lines = [f"{t['title']}: {t['progress']}% ({t['status']})" for t in snap.get("tasks", [])[:8]]
            out = f"Measured Avg Progress: {snap.get('avg_progress')}% · Tasks:\n" + "\n".join(lines)
        elif spec.name == "renew_ios_license":
            import asyncio
            from pathlib import Path

            script = Path(__file__).resolve().parents[3] / "scripts" / "renew_ios_apps.sh"
            args_cmd = ["/bin/zsh", str(script)]
            if bool(prm.get("check_only")):
                args_cmd.append("--check")
            proc = await asyncio.create_subprocess_exec(
                *args_cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                env=macos_controller.ENRICHED_ENV,
            )
            raw_out, _ = await asyncio.wait_for(proc.communicate(), timeout=240.0)
            out = (raw_out or b"").decode("utf-8", errors="replace").strip()[-1200:]
            if proc.returncode != 0:
                return {
                    "ok": False,
                    "tool": spec.name,
                    "risk_level": gate["risk_level"],
                    "latency_ms": int((time.perf_counter() - t0) * 1000),
                    "output": out or "iPhone 16 Pro Max unreachable or locked.",
                }
        else:
            out = "Tool not implemented."

        return {
            "ok": True,
            "tool": spec.name,
            "risk_level": gate["risk_level"],
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "output": str(out)[:2400],
        }
    except Exception as e:  # noqa: BLE001
        return {
            "ok": False,
            "tool": spec.name,
            "risk_level": gate["risk_level"],
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "output": f"Tool error: {e}",
        }
