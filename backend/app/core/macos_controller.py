"""Remote macOS Task Controller — Strictly authorized ONLY for iPhone 16 Pro Max (n2dVtrEv6s11CNTRL)
and MacBook Pro M4 Pro (macbook-pro-m4-pro)."""
import asyncio
import shlex
import subprocess
from pathlib import Path

from . import memory_manager, tailscale_manager

_caffeinate_proc: subprocess.Popen | None = None

ALLOWED_APPS = {
    "Xcode": "Xcode",
    "Claude": "Claude",
    "Antigravity": "Antigravity",
    "Terminal": "Terminal",
    "Safari": "Safari",
    "Finder": "Finder",
    "Activity Monitor": "Activity Monitor",
    "Tailscale": "Tailscale",
}

QUICK_TASKS = {
    "ollama_ps": ["ollama", "ps"],
    "ollama_list": ["ollama", "list"],
    "disk_space": ["df", "-h", "/"],
    "memory_pressure": ["memory_pressure"],
    "git_status": ["git", "status", "-sb"],
    "top_processes": ["ps", "-Ao", "pid,pcpu,pmem,comm", "-r"],
}


def verify_macos_control_permission(db, client_ip: str, caller_device_id: str | None = None) -> dict:
    st = tailscale_manager.get_status(db, client_ip=client_ip, simulated_device_id=caller_device_id)
    caller = st["caller"]
    if not caller.get("is_admin") or caller.get("blocked"):
        raise PermissionError(
            "Access denied (403): Remote macOS control is strictly reserved for iPhone 16 Pro Max and MacBook Pro M4 Pro."
        )
    return caller


def is_keep_awake_active() -> bool:
    global _caffeinate_proc
    return _caffeinate_proc is not None and _caffeinate_proc.poll() is None


def get_volume_state() -> dict:
    try:
        out = subprocess.run(
            ["/usr/bin/osascript", "-e", "get volume settings"],
            capture_output=True, text=True, timeout=3
        ).stdout.strip()
        # e.g. "output volume:50, input volume:50, alert volume:100, output muted:false"
        parts = dict(
            item.strip().split(":")
            for item in out.split(",")
            if ":" in item
        )
        return {
            "volume": int(parts.get("output volume", 50)),
            "muted": parts.get("output muted", "false").strip().lower() == "true",
        }
    except Exception:  # noqa: BLE001
        return {"volume": 50, "muted": False}


async def get_remote_status(db, ollama, client_ip: str, caller_device_id: str | None = None) -> dict:
    caller = verify_macos_control_permission(db, client_ip, caller_device_id)
    vol = get_volume_state()
    clip = ""
    try:
        clip = subprocess.run(["/usr/bin/pbpaste"], capture_output=True, text=True, timeout=2).stdout[:500]
    except Exception:  # noqa: BLE001
        pass
    return {
        "authorized": True,
        "controller": caller["display_name"],
        "controller_id": caller["device_id"],
        "keep_awake": is_keep_awake_active(),
        "volume": vol["volume"],
        "muted": vol["muted"],
        "clipboard_preview": clip,
        "resident_models": await ollama.loaded(),
        "memory": memory_manager.memory(),
        "temperature": memory_manager.temperature(),
        "storage": memory_manager.storage("/"),
        "available_apps": list(ALLOWED_APPS.keys()),
        "available_quick_tasks": list(QUICK_TASKS.keys()),
    }


async def execute_action(db, ollama, models, action: str, params: dict, client_ip: str, caller_device_id: str | None = None) -> dict:
    global _caffeinate_proc
    caller = verify_macos_control_permission(db, client_ip, caller_device_id)
    actor = caller["display_name"]
    output = ""

    if action == "open_app":
        app_name = ALLOWED_APPS.get(str(params.get("app", "")))
        if not app_name:
            raise ValueError(f"App '{params.get('app')}' is not in the allowed macOS app list.")
        await asyncio.create_subprocess_exec("/usr/bin/open", "-a", app_name)
        output = f"Launched / focused '{app_name}' on MacBook Pro M4 Pro."

    elif action == "quit_app":
        app_name = ALLOWED_APPS.get(str(params.get("app", "")))
        if not app_name or app_name == "Tailscale":
            raise ValueError("Cannot quit this application remotely.")
        subprocess.run(["/usr/bin/osascript", "-e", f'tell application "{app_name}" to quit'], timeout=5)
        output = f"Sent quit signal to '{app_name}' on MacBook Pro M4 Pro."

    elif action == "sleep_display":
        subprocess.run(["/usr/bin/pmset", "displaysleepnow"], timeout=4)
        output = "Put MacBook Pro M4 Pro display to sleep."

    elif action == "wake_display":
        subprocess.run(["/usr/bin/caffeinate", "-u", "-t", "2"], timeout=4)
        output = "Woke up MacBook Pro M4 Pro display."

    elif action == "toggle_keep_awake":
        desired = bool(params.get("enabled", not is_keep_awake_active()))
        if desired and not is_keep_awake_active():
            _caffeinate_proc = subprocess.Popen(["/usr/bin/caffeinate", "-dimsu"])
            output = "Enabled Keep-Awake (Caffeinate) on MacBook Pro M4 Pro — Mac will not sleep."
        elif not desired and is_keep_awake_active():
            _caffeinate_proc.terminate()
            _caffeinate_proc = None
            output = "Disabled Keep-Awake on MacBook Pro M4 Pro."
        else:
            output = f"Keep-Awake is already {'ON' if is_keep_awake_active() else 'OFF'}."

    elif action == "set_volume":
        lvl = max(0, min(100, int(params.get("volume", 50))))
        subprocess.run(["/usr/bin/osascript", "-e", f"set volume output volume {lvl}"], timeout=3)
        output = f"Set MacBook Pro M4 Pro speaker volume to {lvl}%."

    elif action == "toggle_mute":
        cur = get_volume_state()["muted"]
        nxt = "false" if cur else "true"
        subprocess.run(["/usr/bin/osascript", "-e", f"set volume output muted {nxt}"], timeout=3)
        output = f"{'Muted' if not cur else 'Unmuted'} MacBook Pro M4 Pro audio."

    elif action == "set_clipboard":
        text = str(params.get("text", ""))[:20000]
        subprocess.run(["/usr/bin/pbcopy"], input=text, text=True, timeout=3)
        output = f"Copied {len(text)} characters from iPhone to MacBook Pro clipboard."

    elif action == "notify_mac":
        msg = str(params.get("message", "Ping from iPhone 16 Pro Max")).replace('"', "'")[:200]
        subprocess.run(
            ["/usr/bin/osascript", "-e", f'display notification "{msg}" with title "AI Workroom · iPhone Remote"'],
            timeout=3,
        )
        output = f"Displayed notification on MacBook Pro: '{msg}'"

    elif action == "unload_all_models":
        loaded = await ollama.loaded()
        for m in loaded:
            await ollama.unload(m["name"])
        output = f"Unloaded {len(loaded)} model(s) from MacBook Pro 48GB Unified Memory."

    elif action == "load_model":
        mname = str(params.get("model", "nemotron-3.5-lightning:latest"))
        await models.load(mname)
        output = f"Loaded model '{mname}' into MacBook Pro Unified Memory."

    elif action == "quick_task":
        tkey = str(params.get("task", "ollama_ps"))
        cmd = QUICK_TASKS.get(tkey)
        if not cmd:
            raise ValueError(f"Unknown quick task '{tkey}'.")
        p = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=str(Path.home() / "Projects" / "AI Workroom" / "01_Workroom"),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        out_bytes, _ = await asyncio.wait_for(p.communicate(), timeout=15)
        lines = out_bytes.decode("utf-8", errors="replace").splitlines()[:35]
        output = "\n".join(lines) or "(Command completed with no output)"

    else:
        raise ValueError(f"Unsupported macOS action: {action}")

    db.audit(actor, f"macos.{action}", str(params.get("app") or params.get("task") or ""), output[:500])
    st = await get_remote_status(db, ollama, client_ip, caller_device_id)
    st["last_output"] = output
    return st
