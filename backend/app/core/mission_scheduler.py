"""Proactive Background Mission Scheduler & Executive Briefing Engine.

Runs persistent scheduled missions in the background (with SQLite checkpoints surviving restarts):
  1. morning_briefing  (Daily 08:00 or Run Now) -> Executive Briefing across Git, RAM/SSD/Battery, Ollama, Memory
  2. health_watchdog   (Every 15m)              -> RAM/SSD/Ollama health monitoring + real-time iPhone alerts
  3. memory_compaction (Every 6h)               -> Sync bge-m3 embeddings + deduplicate & summarize Long-Term Memory
"""
from __future__ import annotations

import asyncio
import json
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import companion_events, macos_controller, memory_manager, memory_store, risk_gate

MISSION_SCHEMA = """
CREATE TABLE IF NOT EXISTS missions (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  kind TEXT NOT NULL,
  description TEXT NOT NULL,
  interval_seconds INTEGER NOT NULL DEFAULT 3600,
  enabled INTEGER NOT NULL DEFAULT 1,
  last_run_at REAL NOT NULL DEFAULT 0,
  last_status TEXT NOT NULL DEFAULT 'idle',
  last_output TEXT NOT NULL DEFAULT '',
  config_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS mission_runs (
  id TEXT PRIMARY KEY,
  mission_id TEXT NOT NULL,
  mission_name TEXT NOT NULL,
  status TEXT NOT NULL,
  output TEXT NOT NULL,
  started_at REAL NOT NULL,
  finished_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mission_runs_started ON mission_runs(started_at DESC);
"""

DEFAULT_MISSIONS = [
    (
        "morning_briefing",
        "Morning Executive Briefing",
        "briefing",
        "Summarizes MacBook Pro hardware health, Git repo status, active Ollama models, and pinned priorities.",
        86400,
        1,
    ),
    (
        "health_watchdog",
        "System Health Watchdog",
        "watchdog",
        "Monitors 48GB Unified Memory pressure, 512GB SSD free space, and Ollama responsiveness every 15 minutes.",
        900,
        1,
    ),
    (
        "memory_compaction",
        "Active Memory Compaction",
        "compaction",
        "Syncs bge-m3 semantic embeddings and deduplicates overlapping Long-Term Memory entries.",
        21600,
        1,
    ),
    (
        "nightly_eval_suite",
        "Nightly 30-Scenario Quality & Security Eval",
        "eval",
        "Runs the V3 30-scenario benchmark across anti-hallucination, P-256 enclave security, router accuracy, and telemetry honesty.",
        43200,
        1,
    ),
    (
        "ios_cert_renew",
        "iOS 7-Day License Auto-Renewal (Day 6 / Friday)",
        "ios_renew",
        "Automatically re-signs & installs AI Workroom and Workstation onto iPhone 16 Pro Max every Friday (and before Day 6) so Apple's 7-day Personal Team license never expires.",
        475200,
        1,
    ),
]


def ensure_tables(db) -> None:
    with db.connect() as c:
        c.executescript(MISSION_SCHEMA)
    for mid, name, kind, desc, interval_s, enabled in DEFAULT_MISSIONS:
        existing = db.query("SELECT id FROM missions WHERE id=?", (mid,))
        if not existing:
            db.execute(
                "INSERT INTO missions(id, name, kind, description, interval_seconds, enabled, last_run_at, last_status, last_output) "
                "VALUES (?, ?, ?, ?, ?, ?, 0, 'idle', '')",
                (mid, name, kind, desc, interval_s, enabled),
            )


def _git_brief(repo_path: Path) -> str:
    if not (repo_path / ".git").exists():
        return f"• {repo_path.name}: (no git repo)"
    try:
        br = subprocess.run(
            ["/usr/bin/git", "-C", str(repo_path), "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True, text=True, timeout=3, env=macos_controller.ENRICHED_ENV,
        ).stdout.strip() or "main"
        st = subprocess.run(
            ["/usr/bin/git", "-C", str(repo_path), "status", "--short"],
            capture_output=True, text=True, timeout=3, env=macos_controller.ENRICHED_ENV,
        ).stdout.splitlines()
        return f"• {repo_path.name} ({br}): {len(st)} changed file(s)" if st else f"• {repo_path.name} ({br}): clean"
    except Exception:  # noqa: BLE001
        return f"• {repo_path.name}: git check skipped"


async def _exec_briefing(db, ollama) -> str:
    mem = memory_manager.memory()
    disk = memory_manager.storage("/")
    try:
        batt = subprocess.run(
            ["/usr/bin/pmset", "-g", "batt"], capture_output=True, text=True, timeout=2, env=macos_controller.ENRICHED_ENV
        ).stdout.strip().splitlines()
        batt_line = batt[-1].strip() if batt else "AC Power"
    except Exception:  # noqa: BLE001
        batt_line = "Unknown"

    try:
        loaded = await asyncio.wait_for(ollama.loaded(), timeout=2.5)
        loaded_str = ", ".join(m.get("name", "") for m in loaded) or "None resident"
    except Exception:  # noqa: BLE001
        loaded_str = "Ollama unreachable"

    home = Path.home()
    repos = [_git_brief(home / "Projects" / "AI Workroom"), _git_brief(home / "Projects" / "AgentFlow")]
    mems = memory_store.list_memories(db, limit=4)
    mem_lines = [f"• [{m['category']}] {m['content'][:95]}" for m in mems] or ["• (No pinned memories yet)"]
    risk_st = risk_gate.list_approvals(db)
    pass_active = risk_st["antigravity_pass"]["active"]
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    return (
        f"☀️ EXECUTIVE BRIEFING · {now_str}\n"
        f"──────────────────────────────\n"
        f"💻 MacBook Pro M4 Pro:\n"
        f"• RAM: {mem.get('used_gb', '?')}/{mem.get('total_gb', 48)} GB ({mem.get('percent', '?')}%)\n"
        f"• SSD Free: {disk.get('free_gb', '?')} GB / {disk.get('total_gb', 512)} GB\n"
        f"• Power: {batt_line}\n"
        f"• Resident AI Models: {loaded_str}\n\n"
        f"🔐 Zero-Trust Security:\n"
        f"• Antigravity Face ID Pass: {'ACTIVE' if pass_active else 'LOCKED (Red Gate)'}\n"
        f"• Pending Face ID Approvals: {risk_st['pending_count']}\n\n"
        f"📦 Active Workspaces:\n" + "\n".join(repos) + "\n\n"
        f"🧠 Top Personal Memory Priorities:\n" + "\n".join(mem_lines)
    )


async def _exec_watchdog(db, ollama) -> tuple[str, bool]:
    mem = memory_manager.memory()
    disk = memory_manager.storage("/")
    oll = await ollama.health()
    issues: list[str] = []
    if float(mem.get("percent", 0)) >= 88.0:
        issues.append(f"High RAM pressure ({mem.get('percent')}%)")
    if float(disk.get("free_gb", 100)) <= 20.0:
        issues.append(f"Low SSD free space ({disk.get('free_gb')} GB)")
    if oll.get("status") != "reachable":
        issues.append("Ollama service unreachable")
    if issues:
        msg = "⚠ Health Watchdog Alert: " + "; ".join(issues)
        return msg, True
    return (
        f"✔ All systems nominal · RAM {mem.get('percent', '?')}% · SSD Free {disk.get('free_gb', '?')} GB · Ollama {oll.get('version', 'ok')}",
        False,
    )


async def run_mission(db, ollama, models, mission_id: str, actor: str = "Scheduler") -> dict:
    ensure_tables(db)
    rows = db.query("SELECT * FROM missions WHERE id=?", (mission_id,))
    if not rows:
        raise ValueError(f"Mission '{mission_id}' not found.")
    m = rows[0]
    run_id = uuid.uuid4().hex[:10]
    started = time.time()

    memory_store.save_checkpoint(
        db,
        checkpoint_id=f"mission-{m['id']}",
        mission_name=m["name"],
        step_index=1,
        total_steps=2,
        status="running",
        state={"mission_id": m["id"], "actor": actor},
    )
    companion_events.publish("mission_status", {"mission_id": m["id"], "name": m["name"], "status": "running"})

    status = "completed"
    alert = False
    try:
        kind = m["kind"]
        if kind == "briefing":
            out = await _exec_briefing(db, ollama)
        elif kind == "watchdog":
            out, alert = await _exec_watchdog(db, ollama)
            status = "alert" if alert else "completed"
        elif kind == "compaction":
            synced = await memory_store.sync_missing_embeddings(db, ollama)
            comp = memory_store.compact_memories(db)
            out = f"🧠 {comp['summary']} (bge-m3 synced: {synced} new vectors)"
        elif kind == "eval":
            from . import eval_harness

            ev = await eval_harness.run_eval_suite(db, ollama=ollama, trigger_source="scheduler")
            alert = ev["passed"] < ev["total"]
            status = "alert" if alert else "completed"
            out = (
                f"📊 V3 Eval Suite: {ev['passed']}/{ev['total']} PASS ({ev['pass_rate']}%) in {ev['duration_ms']}ms · "
                + " · ".join(f"{k}: {v['passed']}/{v['total']}" for k, v in ev["categories"].items())
            )
        elif kind == "ios_renew":
            script = Path(__file__).resolve().parents[3] / "scripts" / "renew_ios_apps.sh"
            if not script.is_file():
                status = "error"
                out = f"⚠ Renewal script not found at {script}"
            else:
                proc = await asyncio.create_subprocess_exec(
                    "/bin/zsh",
                    str(script),
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.STDOUT,
                    env=macos_controller.ENRICHED_ENV,
                )
                raw_out, _ = await asyncio.wait_for(proc.communicate(), timeout=240.0)
                text_out = (raw_out or b"").decode("utf-8", errors="replace").strip()
                tail = "\n".join(text_out.splitlines()[-8:])
                if proc.returncode == 0:
                    status = "completed"
                    alert = False
                    out = f"🔑 Gia hạn thành công AI Workroom & Workstation thêm 7 ngày mới trên iPhone 16 Pro Max.\n{tail}"
                else:
                    status = "alert"
                    alert = True
                    out = f"⏰ Cần mở khoá / kết nối iPhone 16 Pro Max (cùng Wi-Fi hoặc cáp USB) để Agent tự gia hạn chứng chỉ 7 ngày.\n{tail}"
        else:
            cfg = json.loads(m.get("config_json") or "{}")
            prompt = str(cfg.get("prompt") or m["description"])
            out = await macos_controller.execute_ai_automation_command(db, ollama, models, prompt, risk_actor=actor)
    except Exception as e:  # noqa: BLE001
        status = "error"
        out = f"⚠ Mission failed: {e}"

    finished = time.time()
    db.execute(
        "UPDATE missions SET last_run_at=?, last_status=?, last_output=? WHERE id=?",
        (finished, status, out[:3500], m["id"]),
    )
    db.execute(
        "INSERT INTO mission_runs(id, mission_id, mission_name, status, output, started_at, finished_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (run_id, m["id"], m["name"], status, out[:3500], started, finished),
    )
    memory_store.save_checkpoint(
        db,
        checkpoint_id=f"mission-{m['id']}",
        mission_name=m["name"],
        step_index=2,
        total_steps=2,
        status=status,
        state={"mission_id": m["id"], "output_preview": out[:280]},
    )

    evt_type = "health_alert" if alert else ("briefing_ready" if m["kind"] == "briefing" else "mission_completed")
    companion_events.publish(
        evt_type,
        {"run_id": run_id, "mission_id": m["id"], "name": m["name"], "status": status, "output": out[:1200]},
    )
    return {
        "run_id": run_id,
        "mission_id": m["id"],
        "name": m["name"],
        "status": status,
        "output": out,
        "finished_at": finished,
    }


def list_missions_status(db) -> dict:
    ensure_tables(db)
    missions = db.query("SELECT * FROM missions ORDER BY id")
    runs = db.query("SELECT * FROM mission_runs ORDER BY started_at DESC LIMIT 12")
    latest_brief = db.query(
        "SELECT output, finished_at FROM mission_runs WHERE mission_id='morning_briefing' ORDER BY started_at DESC LIMIT 1"
    )
    return {
        "missions": [
            {
                "id": r["id"],
                "name": r["name"],
                "kind": r["kind"],
                "description": r["description"],
                "interval_seconds": r["interval_seconds"],
                "enabled": bool(r["enabled"]),
                "last_run_at": float(r["last_run_at"]),
                "last_status": r["last_status"],
                "last_output": r["last_output"],
            }
            for r in missions
        ],
        "recent_runs": runs,
        "latest_briefing": latest_brief[0]["output"] if latest_brief else None,
    }


def toggle_mission(db, mission_id: str, enabled: bool) -> dict:
    ensure_tables(db)
    n = db.execute("UPDATE missions SET enabled=? WHERE id=?", (1 if enabled else 0, mission_id))
    if n == 0:
        raise ValueError(f"Mission '{mission_id}' not found.")
    return list_missions_status(db)


class MissionScheduler:
    def __init__(self, db, ollama, models):
        self.db, self.ollama, self.models = db, ollama, models
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        ensure_tables(self.db)
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._loop())

    def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()

    async def _loop(self) -> None:
        await asyncio.sleep(8.0)
        while True:
            try:
                now_ts = time.time()
                rows = self.db.query("SELECT id, interval_seconds, last_run_at FROM missions WHERE enabled=1")
                for r in rows:
                    elapsed = now_ts - float(r["last_run_at"])
                    due = elapsed >= max(120, int(r["interval_seconds"]))
                    # Also trigger iOS renewal automatically on Fridays (>= 09:00 local) if not already renewed in the past 20h
                    if r["id"] == "ios_cert_renew" and not due:
                        local_now = datetime.now()
                        if local_now.weekday() == 4 and local_now.hour >= 9 and elapsed >= 20 * 3600:
                            due = True
                    if due:
                        await run_mission(self.db, self.ollama, self.models, r["id"], actor="BackgroundScheduler")
            except asyncio.CancelledError:
                break
            except Exception:  # noqa: BLE001
                pass
            await asyncio.sleep(60.0)
