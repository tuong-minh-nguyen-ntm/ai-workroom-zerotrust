"""Remote macOS Task Controller & Local AI Automation Agent — Strictly authorized ONLY for
iPhone 16 Pro Max (n2dVtrEv6s11CNTRL) and MacBook Pro M4 Pro (macbook-pro-m4-pro)."""
import asyncio
import json
import os
import re
import subprocess
from pathlib import Path

from . import memory_manager, risk_gate, shell_policy, tailscale_manager

_caffeinate_proc: subprocess.Popen | None = None
_last_opened_file: Path | None = None
DEFAULT_AUTOMATION_MODEL = "qwen2.5vl:7b"
RETIRED_AUTOMATION_MODELS = {"inkling-2-mini:latest", "nemotron-3.5-lightning:latest"}
UNLOCK_KEYCHAIN_SERVICE = "com.tuongminhnguyen.aiworkroom.unlock"


def _keychain_account() -> str:
    return os.environ.get("USER") or "admin"


def has_unlock_key_configured() -> bool:
    try:
        r = subprocess.run(
            ["/usr/bin/security", "find-generic-password", "-a", _keychain_account(), "-s", UNLOCK_KEYCHAIN_SERVICE],
            capture_output=True,
            timeout=2,
            env=ENRICHED_ENV,
        )
        return r.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def store_unlock_key_in_keychain(secret: str) -> None:
    if not secret:
        raise ValueError("Password cannot be empty.")
    r = subprocess.run(
        ["/usr/bin/security", "add-generic-password", "-U", "-a", _keychain_account(), "-s", UNLOCK_KEYCHAIN_SERVICE, "-w", secret],
        capture_output=True,
        text=True,
        timeout=4,
        env=ENRICHED_ENV,
    )
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "Could not save unlock key to macOS Keychain.")


def load_unlock_key_from_keychain() -> str | None:
    try:
        r = subprocess.run(
            ["/usr/bin/security", "find-generic-password", "-a", _keychain_account(), "-s", UNLOCK_KEYCHAIN_SERVICE, "-w"],
            capture_output=True,
            text=True,
            timeout=3,
            env=ENRICHED_ENV,
        )
        if r.returncode == 0:
            val = r.stdout.rstrip("\r\n")
            return val if val else None
        return None
    except Exception:  # noqa: BLE001
        return None

ENRICHED_ENV = {
    **os.environ,
    "PATH": "/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin:" + os.environ.get("PATH", ""),
}

ALLOWED_APPS = {
    "Xcode": "Xcode",
    "Safari": "Safari",
    "Antigravity": "Antigravity",
    "Claude": "Claude",
    "ChatGPT": "ChatGPT",
    "Zalo": "Zalo",
    "Terminal": "Terminal",
    "Finder": "Finder",
    "Activity Monitor": "Activity Monitor",
    "Music": "Music",
    "Notes": "Notes",
    "System Settings": "System Settings",
    "Tailscale": "Tailscale",
}

QUICK_TASKS = {
    "running_apps": "List visible running macOS applications",
    "battery_status": "Check MacBook Pro battery & AC power status",
    "ollama_ps": "List currently loaded Ollama models in 48GB RAM",
    "ollama_list": "List all installed local Ollama models",
    "memory_pressure": "Inspect macOS Unified Memory pressure",
    "disk_space": "Check 512GB SSD free space",
    "network_info": "Show LAN & Tailscale IP addresses",
    "top_processes": "Show top CPU & memory processes",
}


def verify_macos_control_permission(db, client_ip: str, caller_device_id: str | None = None) -> dict:
    from . import auth_context

    ctx = auth_context.current_device.get()
    if ctx is not None:
        return auth_context.require_admin()
    # Direct Python unit-test call outside HTTP middleware
    st = tailscale_manager.get_status(db, client_ip=client_ip, simulated_device_id=caller_device_id)
    caller = st["caller"]
    if not caller.get("is_admin") or caller.get("blocked"):
        raise PermissionError(
            "Access denied (403): Remote macOS control requires an authenticated Admin session."
        )
    return caller


def verify_fast_screen_permission(client_ip: str, caller_device_id: str | None = None) -> None:
    """O(1) permission check for 60Hz mouse/touch input & 30 FPS screen streaming."""
    from . import auth_context

    ctx = auth_context.current_device.get()
    if ctx is not None:
        auth_context.require_admin()
        return
    if not tailscale_manager.is_tailscale_or_local_ip(client_ip):
        raise PermissionError("Access denied (403): Non-local IP.")
    if not tailscale_manager.fast_check_admin_access(client_ip, caller_device_id):
        raise PermissionError("Access denied (403): Remote macOS control requires an authenticated Admin session.")


def ensure_system_awake_for_remote() -> None:
    """Prevents macOS idle/system sleep (`sleep 1` / `networkoversleep 0`) from dropping Tailscale & port 4173,
    while still allowing the physical display to dim/sleep normally."""
    global _caffeinate_proc
    if not is_keep_awake_active():
        try:
            _caffeinate_proc = subprocess.Popen(["/usr/bin/caffeinate", "-s", "-i"], env=ENRICHED_ENV)
        except Exception:  # noqa: BLE001
            pass


def is_keep_awake_active() -> bool:
    global _caffeinate_proc
    return _caffeinate_proc is not None and _caffeinate_proc.poll() is None


def get_assigned_automation_model(db) -> str:
    saved = db.get_setting("macos.automation_model", DEFAULT_AUTOMATION_MODEL)
    if (
        not isinstance(saved, str)
        or not saved.strip()
        or "bge" in saved.lower()
        or saved.strip() in RETIRED_AUTOMATION_MODELS
    ):
        if isinstance(saved, str) and saved.strip() in RETIRED_AUTOMATION_MODELS:
            db.set_setting("macos.automation_model", DEFAULT_AUTOMATION_MODEL)
        return DEFAULT_AUTOMATION_MODEL
    return saved.strip()


def set_assigned_automation_model(db, model_name: str) -> str:
    clean = model_name.strip() or DEFAULT_AUTOMATION_MODEL
    db.set_setting("macos.automation_model", clean)
    return clean


def get_running_gui_apps() -> list[str]:
    try:
        out = subprocess.run(
            ["/usr/bin/lsappinfo", "visibleProcessList"],
            capture_output=True,
            text=True,
            timeout=2,
            env=ENRICHED_ENV,
        ).stdout
        names = re.findall(r'"([^"]+)"', out)
        seen = []
        for n in names:
            if n not in seen and n != "UserNotificationCenter":
                seen.append(n)
        return seen
    except Exception:  # noqa: BLE001
        return []


def get_frontmost_app() -> str:
    try:
        front_asn = subprocess.run(
            ["/usr/bin/lsappinfo", "front"],
            capture_output=True,
            text=True,
            timeout=2,
            env=ENRICHED_ENV,
        ).stdout.strip()
        if not front_asn:
            return "Finder"
        info = subprocess.run(
            ["/usr/bin/lsappinfo", "info", "-only", "name", front_asn],
            capture_output=True,
            text=True,
            timeout=2,
            env=ENRICHED_ENV,
        ).stdout
        m = re.search(r'"([^"]+)"', info)
        return m.group(1) if m else "Finder"
    except Exception:  # noqa: BLE001
        return "Finder"


def get_volume_state() -> dict:
    try:
        out = subprocess.run(
            ["/usr/bin/osascript", "-e", "get volume settings"],
            capture_output=True,
            text=True,
            timeout=3,
            env=ENRICHED_ENV,
        ).stdout.strip()
        parts = dict(item.strip().split(":") for item in out.split(",") if ":" in item)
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
        clip = subprocess.run(
            ["/usr/bin/pbpaste"], capture_output=True, text=True, timeout=2, env=ENRICHED_ENV
        ).stdout[:500]
    except Exception:  # noqa: BLE001
        pass

    assigned_model = get_assigned_automation_model(db)
    try:
        loaded_models = await asyncio.wait_for(ollama.loaded(), timeout=2.5)
    except Exception:  # noqa: BLE001
        loaded_models = []
    loaded_names = [m.get("name", "") for m in loaded_models]
    is_model_warm = assigned_model in loaded_names or any(
        assigned_model.split(":")[0] in n for n in loaded_names
    )

    return {
        "authorized": True,
        "controller": caller["display_name"],
        "controller_id": caller["device_id"],
        "keep_awake": is_keep_awake_active(),
        "volume": vol["volume"],
        "muted": vol["muted"],
        "clipboard_preview": clip,
        "frontmost_app": get_frontmost_app(),
        "running_apps": get_running_gui_apps(),
        "automation_model": assigned_model,
        "automation_model_loaded": is_model_warm,
        "unlock_configured": has_unlock_key_configured(),
        "resident_models": loaded_models,
        "memory": memory_manager.memory(),
        "temperature": memory_manager.temperature(),
        "storage": memory_manager.storage("/"),
        "available_apps": list_installed_apps(),
        "available_quick_tasks": list(QUICK_TASKS.keys()),
        "antigravity_pass": risk_gate.get_antigravity_pass(db),
        "risk_pending_count": risk_gate.list_approvals(db)["pending_count"],
    }


async def _run_quick_task(tkey: str) -> str:
    if tkey == "running_apps":
        apps = get_running_gui_apps()
        front = get_frontmost_app()
        return f"Frontmost App: {front}\nRunning GUI Apps ({len(apps)}): " + ", ".join(apps)

    if tkey == "battery_status":
        cmds = ["/usr/bin/pmset", "-g", "batt"]
    elif tkey == "ollama_ps":
        cmds = ["/usr/local/bin/ollama", "ps"]
    elif tkey == "ollama_list":
        cmds = ["/usr/local/bin/ollama", "list"]
    elif tkey == "disk_space":
        cmds = ["/bin/df", "-h", "/"]
    elif tkey == "memory_pressure":
        cmds = ["/usr/bin/memory_pressure"]
    elif tkey == "network_info":
        cmds = ["/sbin/ifconfig"]
    elif tkey == "top_processes":
        cmds = ["/bin/ps", "-Ao", "pid,pcpu,pmem,comm", "-r"]
    elif tkey == "git_status":
        apps = get_running_gui_apps()
        return f"Active Workspace: ~/Projects/AI Workroom\nRunning GUI Apps: {', '.join(apps)}"
    else:
        raise ValueError(f"Unknown quick task '{tkey}'.")

    p = await asyncio.create_subprocess_exec(
        *cmds,
        cwd=str(Path.home() / "Projects" / "AI Workroom"),
        env=ENRICHED_ENV,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    out_bytes, _ = await asyncio.wait_for(p.communicate(), timeout=15)
    text = out_bytes.decode("utf-8", errors="replace")
    if tkey == "network_info":
        ips = [ip for ip in re.findall(r"inet (\d+\.\d+\.\d+\.\d+)", text) if ip != "127.0.0.1"]
        return "Active MacBook Pro IPv4 Addresses:\n" + "\n".join(f"• {ip}" for ip in ips)
    lines = text.splitlines()[:25]
    return "\n".join(lines) or "(Command completed with no output)"


_installed_apps_cache: tuple[float, list[str]] = (0.0, [])


def list_installed_apps(force: bool = False) -> list[str]:
    """Scan all installed macOS GUI applications across /Applications, /System/Applications, ~/Applications."""
    global _installed_apps_cache
    import time as _t

    now_ts = _t.time()
    if not force and _installed_apps_cache[1] and (now_ts - _installed_apps_cache[0]) < 60.0:
        return _installed_apps_cache[1]

    found: set[str] = set(ALLOWED_APPS.keys())
    search_dirs = [
        Path("/Applications"),
        Path("/System/Applications"),
        Path("/System/Applications/Utilities"),
        Path.home() / "Applications",
    ]
    for d in search_dirs:
        if not d.is_dir():
            continue
        try:
            for item in d.iterdir():
                if item.suffix == ".app":
                    found.add(item.stem)
        except Exception:  # noqa: BLE001
            continue
    ordered = sorted(found, key=lambda s: (0 if s in ALLOWED_APPS else 1, s.lower()))
    _installed_apps_cache = (now_ts, ordered)
    return ordered


def _resolve_app_name(raw: str) -> str:
    clean = raw.strip().strip("'\"")
    for k, v in ALLOWED_APPS.items():
        if k.lower() == clean.lower():
            return v
    low = clean.lower()
    alias_map = {
        "xcode": "Xcode",
        "safari": "Safari",
        "browser": "Safari",
        "trình duyệt": "Safari",
        "antigravity": "Antigravity",
        "claude": "Claude",
        "chatgpt": "ChatGPT",
        "zalo": "Zalo",
        "terminal": "Terminal",
        "finder": "Finder",
        "activity monitor": "Activity Monitor",
        "music": "Music",
        "nhạc": "Music",
        "notes": "Notes",
        "ghi chú": "Notes",
        "settings": "System Settings",
        "system settings": "System Settings",
        "cài đặt": "System Settings",
        "tailscale": "Tailscale",
        "chrome": "Google Chrome",
        "vscode": "Visual Studio Code",
        "vs code": "Visual Studio Code",
        "mail": "Mail",
        "calendar": "Calendar",
        "messages": "Messages",
        "tin nhắn": "Messages",
    }
    if low in alias_map:
        return alias_map[low]
    # Fuzzy match against ALL installed macOS apps
    for app_name in list_installed_apps():
        if app_name.lower() == low:
            return app_name
    for app_name in list_installed_apps():
        if low in app_name.lower():
            return app_name
    return clean


async def _execute_primitive(
    db,
    ollama,
    models,
    action: str,
    params: dict,
    *,
    bypass_risk_gate: bool = False,
    risk_source: str = "macos_control",
    risk_actor: str = "Local",
    raw_text: str = "",
) -> str:
    global _caffeinate_proc

    if not bypass_risk_gate:
        gate = risk_gate.evaluate_gate(
            db,
            action=action,
            params=params,
            raw_text=raw_text,
            source=risk_source,
            created_by=risk_actor,
        )
        if not gate["allowed"]:
            raise risk_gate.RiskApprovalRequired(gate["approval"])

    if action == "open_app":
        app_name = _resolve_app_name(str(params.get("app", "")))
        if not app_name:
            raise ValueError("Please specify an application name to open.")
        p = await asyncio.create_subprocess_exec(
            "/usr/bin/open", "-a", app_name,
            env=ENRICHED_ENV,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _, errb = await asyncio.wait_for(p.communicate(), timeout=5)
        if p.returncode != 0:
            raise ValueError(errb.decode("utf-8", errors="replace").strip() or f"Could not open '{app_name}'.")
        return f"✔ Opened and focused '{app_name}' on MacBook Pro M4 Pro."

    if action == "quit_app":
        app_name = _resolve_app_name(str(params.get("app", "")))
        if not app_name or app_name.lower() in ("tailscale", "finder", "loginwindow"):
            raise ValueError(f"Cannot quit protected system app '{app_name}'.")
        # Step 1: Graceful quit via AppleScript (short timeout) + SIGTERM via killall/pkill
        try:
            subprocess.run(
                shell_policy.osascript_with_args(["tell application (item 1 of argv) to quit"], app_name),
                capture_output=True,
                timeout=1.5,
                env=ENRICHED_ENV,
            )
        except Exception:  # noqa: BLE001
            pass
        subprocess.run(["/usr/bin/killall", "-TERM", app_name], capture_output=True, timeout=2, env=ENRICHED_ENV)
        subprocess.run(["/usr/bin/pkill", "-TERM", "-fi", f"/{app_name}.app/"], capture_output=True, timeout=2, env=ENRICHED_ENV)
        await asyncio.sleep(0.35)
        # Step 2: Force-terminate (SIGKILL) any remaining processes so the app is 100% completely quit
        subprocess.run(["/usr/bin/killall", "-9", app_name], capture_output=True, timeout=2, env=ENRICHED_ENV)
        subprocess.run(["/usr/bin/pkill", "-9", "-fi", f"/{app_name}.app/"], capture_output=True, timeout=2, env=ENRICHED_ENV)
        await asyncio.sleep(0.25)
        return f"✔ Completely quit '{app_name}' on MacBook Pro M4 Pro."

    if action == "open_url":
        raw_url = str(params.get("url", "")).strip()
        if not raw_url:
            raise ValueError("Please provide a URL to open.")
        if not re.match(r"^https?://", raw_url, re.IGNORECASE):
            raw_url = "https://" + raw_url
        await asyncio.create_subprocess_exec("/usr/bin/open", raw_url, env=ENRICHED_ENV)
        return f"✔ Opened URL '{raw_url}' in browser on MacBook Pro M4 Pro."

    if action == "open_path":
        raw_path = str(params.get("path", "~/Projects/AI Workroom")).strip()
        expanded = str(Path(raw_path).expanduser())
        await asyncio.create_subprocess_exec("/usr/bin/open", expanded, env=ENRICHED_ENV)
        return f"✔ Opened folder '{expanded}' in Finder on MacBook Pro M4 Pro."

    if action == "open_file":
        global _last_opened_file
        query = str(params.get("query", "")).strip().strip("\"'`")
        with_app = str(params.get("app", "")).strip()
        found = find_file_on_mac(query)
        if not found:
            raise ValueError(f"Could not find file '{query}' in ~/Documents, ~/Downloads, ~/Desktop, ~/Projects, or Spotlight.")
        cmd = ["/usr/bin/open"]
        if with_app:
            cmd += ["-a", _resolve_app_name(with_app)]
        cmd.append(str(found))
        await asyncio.create_subprocess_exec(*cmd, env=ENRICHED_ENV)
        _last_opened_file = found
        return f"✔ Found and opened '{found}' on MacBook Pro M4 Pro."

    if action == "close_file":
        from . import macos_screen

        query = str(params.get("query", "")).strip().strip("\"'`")
        target_name = query
        if not target_name and _last_opened_file:
            target_name = _last_opened_file.name
        closed_via_app = False
        if target_name:
            found = find_file_on_mac(target_name)
            stem_low = (found.stem if found else Path(target_name).stem).lower()
            ext_low = (found.suffix if found else Path(target_name).suffix).lower()
            # Infer likely viewer app for the file extension
            viewer_map = {
                ".pdf": "Preview",
                ".png": "Preview",
                ".jpg": "Preview",
                ".jpeg": "Preview",
                ".txt": "TextEdit",
                ".rtf": "TextEdit",
                ".md": "TextEdit",
                ".docx": "Microsoft Word",
                ".doc": "Microsoft Word",
                ".pages": "Pages",
                ".xlsx": "Microsoft Excel",
            }
            viewer = viewer_map.get(ext_low)
            if viewer:
                try:
                    script = (
                        f'tell application "{viewer}"\n'
                        f'  repeat with w in windows\n'
                        f'    if (name of w as string) contains "{stem_low}" then close w\n'
                        f'  end repeat\n'
                        f'end tell'
                    )
                    r = subprocess.run(["/usr/bin/osascript", "-e", script], capture_output=True, timeout=1.5, env=ENRICHED_ENV)
                    if r.returncode == 0:
                        closed_via_app = True
                except Exception:  # noqa: BLE001
                    pass
                # If Preview/TextEdit was viewing it, also close via Cmd+W
        macos_screen.send_shortcut("cmd_w")
        label = target_name or "active file window"
        return f"✔ Closed '{label}' on MacBook Pro M4 Pro" + (" (closed matching viewer window + Cmd+W)." if closed_via_app else " (sent Cmd+W to active document).")

    if action == "save_file":
        from . import macos_screen

        query = str(params.get("query", "")).strip().strip("\"'`")
        content = params.get("content")
        folder = str(params.get("folder", "~/Desktop")).strip()
        if content is not None and query:
            # Write or update the file directly on MacBook Pro
            existing = find_file_on_mac(query)
            target_path = existing if existing else (Path(folder).expanduser() / query)
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_text(str(content), encoding="utf-8")
            _last_opened_file = target_path
            return f"✔ Saved file '{target_path}' ({len(str(content))} chars) on MacBook Pro M4 Pro."
        # Save active document in the frontmost app via Cmd+S
        macos_screen.send_shortcut("cmd_s")
        label = query or (_last_opened_file.name if _last_opened_file else "active document")
        return f"✔ Saved '{label}' on MacBook Pro M4 Pro (sent Cmd+S)."

    if action == "sleep_display":
        subprocess.run(["/usr/bin/pmset", "displaysleepnow"], timeout=4, env=ENRICHED_ENV)
        return "✔ Put MacBook Pro M4 Pro display to sleep."

    if action == "wake_display":
        subprocess.Popen(["/usr/bin/caffeinate", "-u", "-t", "5"], env=ENRICHED_ENV)
        return "✔ Woke up MacBook Pro M4 Pro display."

    if action == "save_unlock_key":
        secret = str(params.get("secret", ""))
        store_unlock_key_in_keychain(secret)
        return "✔ Saved Mac unlock credential securely inside macOS Keychain (encrypted by Apple Secure Enclave)."

    if action == "lock_mac":
        from . import macos_screen
        macos_screen.send_shortcut("lock_screen")
        return "🔒 Locked MacBook Pro M4 Pro screen remotely."

    if action == "unlock_mac_faceid":
        from . import auth_context, device_auth

        dev = auth_context.require_admin()
        device_auth.verify_signed_challenge(
            db,
            device_id=dev["id"],
            nonce=str(params.get("nonce", "")),
            scope="unlock_mac",
            target_id="macbook",
            signature_b64=str(params.get("signature_b64", "")),
        )
        secret = load_unlock_key_from_keychain()
        if not secret:
            raise ValueError("No unlock key configured in macOS Keychain yet. Tap '🔑' on iPhone to save it once.")
        from . import macos_screen
        subprocess.Popen(["/usr/bin/caffeinate", "-u", "-t", "10"], env=ENRICHED_ENV)
        await asyncio.sleep(0.75)
        state = await asyncio.to_thread(macos_screen.wake_and_unlock_screen, secret)
        if state == "already_unlocked":
            return "🔓 Face ID verified — MacBook Pro M4 Pro display is awake and already unlocked."
        return "🔓 Face ID verified on iPhone 16 Pro Max — woke display and unlocked MacBook Pro M4 Pro."

    if action == "toggle_keep_awake":
        desired = bool(params.get("enabled", not is_keep_awake_active()))
        if desired and not is_keep_awake_active():
            _caffeinate_proc = subprocess.Popen(["/usr/bin/caffeinate", "-dimsu"], env=ENRICHED_ENV)
            return "✔ Enabled Keep-Awake (Caffeinate) on MacBook Pro M4 Pro — Mac will stay awake."
        if not desired and is_keep_awake_active():
            _caffeinate_proc.terminate()
            _caffeinate_proc = None
            return "✔ Disabled Keep-Awake on MacBook Pro M4 Pro."
        return f"Keep-Awake is already {'ON' if is_keep_awake_active() else 'OFF'}."

    if action == "set_volume":
        lvl = max(0, min(100, int(params.get("volume", 50))))
        mute_clause = "without output muted" if lvl > 0 else "with output muted"
        subprocess.run(
            ["/usr/bin/osascript", "-e", f"set volume output volume {lvl} {mute_clause}"],
            timeout=3,
            env=ENRICHED_ENV,
        )
        return f"✔ Set MacBook Pro M4 Pro speaker volume to {lvl}% ({'Unmuted' if lvl > 0 else 'Muted'})."

    if action == "toggle_mute":
        cur = get_volume_state()["muted"]
        nxt = "false" if cur else "true"
        subprocess.run(
            ["/usr/bin/osascript", "-e", f"set volume output muted {nxt}"],
            timeout=3,
            env=ENRICHED_ENV,
        )
        return f"✔ {'Unmuted' if cur else 'Muted'} MacBook Pro M4 Pro audio."

    if action == "play_sound":
        sound = str(params.get("sound", "Glass")).strip()
        sound_file = f"/System/Library/Sounds/{sound}.aiff"
        if not Path(sound_file).exists():
            sound_file = "/System/Library/Sounds/Glass.aiff"
        subprocess.run(
            ["/usr/bin/osascript", "-e", "set volume output muted false"],
            timeout=2,
            env=ENRICHED_ENV,
        )
        subprocess.Popen(["/usr/bin/afplay", sound_file], env=ENRICHED_ENV)
        return f"✔ Played '{Path(sound_file).stem}' chime on MacBook Pro M4 Pro speakers."

    if action == "say_tts":
        return "Read-aloud (TTS) on macOS is disabled."

    if action == "set_clipboard":
        text = str(params.get("text", ""))[:20000]
        subprocess.run(["/usr/bin/pbcopy"], input=text, text=True, timeout=3, env=ENRICHED_ENV)
        return f"✔ Copied {len(text)} characters from iPhone to MacBook Pro clipboard."

    if action == "get_clipboard":
        clip = subprocess.run(
            ["/usr/bin/pbpaste"], capture_output=True, text=True, timeout=2, env=ENRICHED_ENV
        ).stdout[:2000]
        return f"MacBook Pro Clipboard Content:\n{clip or '(Clipboard is empty)'}"

    if action == "notify_mac":
        msg = str(params.get("message", "Ping from iPhone 16 Pro Max")).replace('"', "'")[:240]
        subprocess.run(
            shell_policy.osascript_with_args(
                ['display notification (item 1 of argv) with title "AI Workroom"'], msg
            ),
            timeout=3,
            env=ENRICHED_ENV,
        )
        return f"✔ Displayed notification banner on MacBook Pro: '{msg}'"

    if action == "unload_all_models":
        loaded = await ollama.loaded()
        for m in loaded:
            await ollama.unload(m["name"])
        return f"✔ Unloaded {len(loaded)} model(s) from MacBook Pro 48GB Unified Memory."

    if action == "load_model":
        mname = str(params.get("model", DEFAULT_AUTOMATION_MODEL))
        await models.load(mname)
        return f"✔ Loaded model '{mname}' into MacBook Pro Unified Memory."

    if action == "set_automation_model":
        mname = str(params.get("model", DEFAULT_AUTOMATION_MODEL)).strip()
        assigned = set_assigned_automation_model(db, mname)
        asyncio.create_task(models.load(assigned))
        return (
            f"✔ Assigned '{assigned}' as the dedicated Local Automation Model and started pinning it in "
            f"MacBook Pro 48GB Unified Memory (ready for iPhone commands)."
        )

    if action == "warm_automation_model":
        assigned = get_assigned_automation_model(db)
        asyncio.create_task(models.load(assigned))
        return (
            f"✔ Pre-warming & pinning Local Automation Model '{assigned}' in MacBook Pro 48GB Unified Memory. "
            f"Ready for instant iPhone remote execution."
        )

    if action == "run_shell":
        cmd_str = str(params.get("command", "")).strip()
        if not cmd_str:
            raise ValueError("Enter a shell command to execute on MacBook Pro.")
        blocked_patterns = ["rm -rf /", "mkfs", "dd if="]
        if any(bp in cmd_str for bp in blocked_patterns):
            raise ValueError("Blocked unsafe destructive command.")
        _cwd = str(Path.home() / "Projects" / "AI Workroom")
        _ro = shell_policy.parse_readonly(cmd_str)
        if _ro is not None:
            return f"$ {cmd_str}\n" + await shell_policy.run_readonly(_ro, cwd=_cwd, env=ENRICHED_ENV)
        p = await asyncio.create_subprocess_shell(
            cmd_str,
            cwd=_cwd,
            env=ENRICHED_ENV,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        try:
            out_bytes, _ = await asyncio.wait_for(p.communicate(), timeout=20)
        except asyncio.TimeoutError:
            p.kill()
            await p.wait()
            return f"$ {cmd_str}\n(timed out after 20 s and was killed)"
        out_txt = out_bytes.decode("utf-8", errors="replace").strip()
        return f"$ {cmd_str}\n{out_txt[:3500] or '(Command completed with exit code 0)'}"

    if action == "quick_task":
        tkey = str(params.get("task", "ollama_ps"))
        return await _run_quick_task(tkey)

    if action == "toggle_dark_mode":
        subprocess.run(
            ["/usr/bin/osascript", "-e", 'tell application "System Events" to tell appearance preferences to set dark mode to not dark mode'],
            timeout=3,
            env=ENRICHED_ENV,
        )
        return "✔ Toggled macOS Dark/Light appearance on MacBook Pro M4 Pro."

    if action == "list_installed_apps":
        apps = list_installed_apps(force=True)
        return f"Installed macOS Apps ({len(apps)}):\n" + ", ".join(apps[:80])

    if action == "antigravity_gui":
        return await _run_antigravity_gui_automation(db, ollama, models, params)

    raise ValueError(f"Unsupported macOS action: {action}")


def _heuristic_extract_antigravity_spec(raw: str) -> dict:
    """Fast bilingual fallback/seed parser for Antigravity UI instructions."""
    spec: dict = {
        "section": "",
        "new_conversation": bool(re.search(r"\b(new conversation|cuộc trò chuyện mới|tạo mới|chat mới)\b", raw, re.IGNORECASE)),
        "model": "",
        "prompt": "",
        "send": not bool(re.search(r"\b(không gửi|đừng gửi|chưa gửi|do not send|don't send)\b", raw, re.IGNORECASE)),
    }
    sec_m = re.search(
        r"(?:vào\s+mục|mở\s+mục|mục|vào\s+project|vào\s+dự\s+án|into\s+section|open\s+section)\s+[\"'“”‘’]?([^\"'“”‘’,\n]+?)(?=[\"'“”‘’]?(?:\s+(?:và|rồi|sau đó|dán|paste|nhập|gửi|chọn|with|and|then)\b|[,\n]|$))",
        raw,
        re.IGNORECASE,
    )
    if sec_m:
        spec["section"] = sec_m.group(1).strip()

    mod_m = re.search(
        r"(?:chọn\s+models?|đổi\s+models?|dùng\s+models?|select\s+models?|use\s+models?|models?\s*(?:là|:))\s+[\"'“”‘’]?([A-Za-z0-9\.\-\s]+?)(?=[\"'“”‘’]?(?:\s+(?:và|rồi|sau đó|dán|paste|vào|để)\b|[,:\n]|$))",
        raw,
        re.IGNORECASE,
    )
    if mod_m:
        spec["model"] = mod_m.group(1).strip()

    # Extract quoted prompt, colon-delimited prompt, or second-line prompt
    colon_m = re.search(r":\s*([^\n].*)$", raw, re.DOTALL)
    quote_m = re.search(r"[\"'“”]([^\"'“”]{3,})[\"'“”]", raw, re.DOTALL)
    if colon_m:
        spec["prompt"] = colon_m.group(1).strip().strip("\"'“”")
    elif quote_m:
        cand = quote_m.group(1).strip()
        if cand.lower() not in (spec["section"].lower(), spec["model"].lower()):
            spec["prompt"] = cand
    elif "\n" in raw:
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        if len(lines) >= 2:
            spec["prompt"] = "\n".join(lines[1:]).strip()
    return spec


async def _run_antigravity_gui_automation(db, ollama, models, params: dict) -> str:
    raw = str(params.get("raw_prompt") or "").strip()
    spec = {
        "section": str(params.get("section") or ""),
        "new_conversation": bool(params.get("new_conversation", False)),
        "model": str(params.get("model") or ""),
        "prompt": str(params.get("prompt") or ""),
        "send": bool(params.get("send", True)),
    }

    if raw:
        heur = _heuristic_extract_antigravity_spec(raw)
        for k, v in heur.items():
            if not spec.get(k) and v:
                spec[k] = v
        if "send" in heur:
            spec["send"] = heur["send"]

        # Use the assigned Local Model (qwen2.5vl:7b) when free-form prompt extraction is needed
        assigned_model = get_assigned_automation_model(db)
        extract_sys = (
            "Extract Antigravity UI automation fields from the user's Vietnamese or English instruction.\n"
            "Return ONLY valid JSON with exact keys:\n"
            '{"section": "<sidebar conversation or project name, e.g. AI Local, or empty>", '
            '"new_conversation": false, '
            '"model": "<model name to select, e.g. Gemini 4 Carbon, or empty>", '
            '"prompt": "<exact prompt text to paste into chat box, excluding the outer meta-instructions>", '
            '"send": true}'
        )
        if not spec["prompt"] or (not spec["section"] and "mục" in raw.lower()):
            try:
                await models.ensure(assigned_model)
                models.acquire(assigned_model)
                try:
                    opts = {"temperature": 0.0, "max_tokens": 300, "keep_alive": "30m"}
                    if "deepseek-r1" not in assigned_model:
                        opts["think"] = False
                    reply = await asyncio.wait_for(
                        ollama.chat(
                            assigned_model,
                            [
                                {"role": "system", "content": extract_sys},
                                {"role": "user", "content": raw},
                            ],
                            opts,
                        ),
                        timeout=18,
                    )
                    jm = re.search(r"\{.*\}", reply, re.DOTALL)
                    if jm:
                        parsed = json.loads(jm.group(0))
                        if isinstance(parsed, dict):
                            if parsed.get("section") and not spec["section"]:
                                spec["section"] = str(parsed["section"]).strip()
                            if parsed.get("model") and not spec["model"]:
                                spec["model"] = str(parsed["model"]).strip()
                            if parsed.get("prompt") and not spec["prompt"]:
                                spec["prompt"] = str(parsed["prompt"]).strip()
                            if isinstance(parsed.get("new_conversation"), bool):
                                spec["new_conversation"] = parsed["new_conversation"]
                            if isinstance(parsed.get("send"), bool):
                                spec["send"] = parsed["send"]
                finally:
                    models.release(assigned_model)
            except Exception:  # noqa: BLE001
                pass

    ui_bin = Path(__file__).resolve().parents[2] / "bin" / "antigravity_ui"
    if not ui_bin.exists():
        raise RuntimeError("antigravity_ui helper binary is missing.")

    payload_bytes = json.dumps(spec, ensure_ascii=False).encode("utf-8")
    proc = await asyncio.create_subprocess_exec(
        str(ui_bin),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=ENRICHED_ENV,
    )
    out_b, err_b = await asyncio.wait_for(proc.communicate(payload_bytes), timeout=20.0)
    out_str = out_b.decode("utf-8", errors="replace").strip()
    try:
        res_json = json.loads(out_str.splitlines()[-1]) if out_str else {}
    except Exception:  # noqa: BLE001
        res_json = {}

    if not res_json.get("ok"):
        err_msg = res_json.get("error") or err_b.decode("utf-8", errors="replace").strip() or out_str
        raise RuntimeError(f"Antigravity UI automation error: {err_msg}")

    logs = res_json.get("logs") or ["✔ Executed Antigravity UI command."]
    return "\n".join(str(x) for x in logs)


_SKIP_DIRS = {"node_modules", ".git", ".venv", "venv", "DerivedData", "__pycache__", ".build", "build"}


def _norm_name(s: str) -> str:
    return re.sub(r"[\s_\-]+", "", s.lower())


def find_file_on_mac(query: str) -> Path | None:
    """Finds a file on MacBook Pro with exact, stem, and fuzzy (space/underscore-insensitive) matching
    across ~/Documents, ~/Downloads, ~/Desktop, ~/Projects, and Spotlight."""
    clean = query.strip().strip("\"'`.,!?")
    if not clean:
        return None
    direct = Path(clean).expanduser()
    if direct.exists() and direct.is_file():
        return direct.resolve()

    target_name = Path(clean).name
    target_low = target_name.lower()
    target_norm = _norm_name(target_name)
    target_stem_norm = _norm_name(Path(target_name).stem)
    tokens = [t for t in re.split(r"[\s_\-\.]+", target_low) if len(t) >= 2]

    home = Path.home()
    priority_roots = [home / "Documents", home / "Downloads", home / "Desktop", home / "Projects"]

    best_exact: Path | None = None
    best_stem: Path | None = None
    best_fuzzy: list[tuple[int, Path]] = []

    for root_idx, root in enumerate(priority_roots):
        if not root.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS and not d.startswith(".")]
            for fn in filenames:
                fn_low = fn.lower()
                if fn_low == target_low:
                    best_exact = Path(dirpath) / fn
                    break
                fn_stem_norm = _norm_name(Path(fn).stem)
                fn_norm = _norm_name(fn)
                if fn_stem_norm == target_stem_norm or fn_norm == target_norm:
                    if best_stem is None or fn_low.endswith(".pdf"):
                        best_stem = Path(dirpath) / fn
                elif tokens and all(tok in fn_low for tok in tokens):
                    # Prefer PDF/DOCX/MD/TXT over source/cache files
                    ext_bonus = 0 if fn_low.endswith((".pdf", ".docx", ".md", ".txt", ".pages")) else 5
                    best_fuzzy.append((root_idx * 10 + ext_bonus, Path(dirpath) / fn))
            if best_exact:
                break
        if best_exact:
            return best_exact

    if best_stem:
        return best_stem
    if best_fuzzy:
        best_fuzzy.sort(key=lambda pair: pair[0])
        return best_fuzzy[0][1]

    # Fallback: macOS Spotlight mdfind (supports wildcard fuzzy match even across iCloud Drive)
    try:
        wildcard = "*" + "*".join(tokens) + "*" if tokens else f"*{target_name}*"
        out = subprocess.run(
            ["/usr/bin/mdfind", "-onlyin", str(home), f'kMDItemFSName == "{wildcard}"c'],
            capture_output=True,
            text=True,
            timeout=3,
            env=ENRICHED_ENV,
        ).stdout.splitlines()
        cleaned = [
            Path(p)
            for p in out
            if p.strip()
            and Path(p).is_file()
            and not any(bad in p for bad in ("node_modules", "/venv/", "/.venv/", "/Library/Caches", "/Library/Application Support"))
        ]
        if cleaned:
            cleaned.sort(
                key=lambda p: (
                    0 if str(p).startswith((str(home / "Documents"), str(home / "Downloads"), str(home / "Desktop"), str(home / "Projects"))) else 1,
                    0 if p.suffix.lower() in (".pdf", ".docx", ".md", ".txt", ".pages") else 1,
                )
            )
            return cleaned[0]
    except Exception:  # noqa: BLE001
        pass
    return None


def _extract_file_phrase(raw: str, verbs_pattern: str) -> str:
    """Extracts a filename with or without extension after 'mở file / đóng file / lưu file / open file'."""
    # First check explicit extension match
    ext_m = re.search(
        r"([~/A-Za-z0-9_\-\.\s]*?[A-Za-z0-9_\-]+\.(?:md|txt|py|swift|js|ts|tsx|jsx|json|yaml|yml|pdf|docx|doc|xlsx|pptx|pages|rtf|csv|html|css|sh|zsh|c|cpp|h|rs|go|java|png|jpg|jpeg|mp4|mov|xcodeproj))\b",
        raw,
        re.IGNORECASE,
    )
    if ext_m:
        fname = ext_m.group(1).strip()
        if "/" not in fname and " " in fname:
            # Check if it's a multi-word filename like "Nguyen Tuong Minh CV.pdf"
            after_kw = re.search(rf"(?:{verbs_pattern})\s+(?:file|tệp|tài liệu|document)?\s*(.+)", fname, re.IGNORECASE)
            fname = after_kw.group(1).strip() if after_kw else fname.split()[-1]
        return fname

    # Next check natural file name WITHOUT extension (e.g. "Mở file Nguyen Tuong Minh CV trên macbook")
    nat_m = re.search(
        rf"(?:{verbs_pattern})\s+(?:giúp\s+(?:tôi|mình)\s+)?(?:file|tệp|tài liệu|document)\s+[\"'`]?([^\"'`\n]+?)[\"'`]?(?:\s+(?:trên|ở|bằng|trong|với|on|in|with|using)\b|$)",
        raw,
        re.IGNORECASE,
    )
    if nat_m:
        return nat_m.group(1).strip().strip("\"'`.,!?")
    return ""


def parse_natural_macos_intent(prompt: str) -> list[tuple[str, dict]]:
    """Fast bilingual (Vietnamese + English) intent parser for macOS remote actions (Open, Close, Save files + Apps/System)."""
    raw = prompt.strip()
    low = raw.lower()
    steps: list[tuple[str, dict]] = []

    # 0. Antigravity Desktop GUI Automation (controlled by Local AI Model, e.g.
    # "hãy mở antigravity vào mục AI Local và dán prompt này vào khung chat sau đó gửi đi cho tôi, chọn models gemini 4 carbon")
    if "antigravity" in low and any(
        w in low
        for w in [
            "vào mục", "vao muc", "khung chat", "dán", "paste", "gửi", "nhập", "chọn model",
            "models", "model ", "new conversation", "cuộc trò chuyện", "chat box", "send",
        ]
    ):
        steps.append(("antigravity_gui", {"raw_prompt": raw}))
        return steps

    # 0A. Save / Create file (e.g. "lưu file", "save file", "lưu file notes.txt với nội dung ...")
    if any(w in low for w in ["lưu file", "lưu tệp", "lưu tài liệu", "save file", "save document", "tạo file", "create file", "ghi file"]):
        content_m = re.search(r"(?:với nội dung|nội dung|with content|content)\s*[:\-]?\s*(.+)$", raw, re.IGNORECASE | re.DOTALL)
        fname = _extract_file_phrase(raw, r"lưu|tạo|ghi|save|create|write")
        folder = "~/Desktop"
        if "documents" in low or "tài liệu" in low:
            folder = "~/Documents"
        elif "projects" in low:
            folder = "~/Projects"
        elif "downloads" in low:
            folder = "~/Downloads"
        prm: dict = {"query": fname, "folder": folder}
        if content_m:
            prm["content"] = content_m.group(1).strip()
        steps.append(("save_file", prm))
        return steps

    # 0B. Close file (e.g. "đóng file Agent.md", "đóng file Nguyen Tuong Minh CV", "close file")
    if any(w in low for w in ["đóng file", "tắt file", "đóng tệp", "đóng tài liệu", "close file", "close document"]):
        fname = _extract_file_phrase(raw, r"đóng|tắt|close")
        steps.append(("close_file", {"query": fname}))
        return steps

    # 0C. Open specific file by name or path (WITH or WITHOUT extension, e.g. "Mở file Nguyen Tuong Minh CV trên macbook")
    is_open_cmd = any(w in low for w in ["mở", "bật", "xem", "open", "launch", "show", "reveal"])
    if is_open_cmd:
        fname = _extract_file_phrase(raw, r"mở|bật|xem|open|launch|show|reveal")
        if fname:
            with_app = ""
            for app_kw, app_name in [
                ("vs code", "Visual Studio Code"),
                ("vscode", "Visual Studio Code"),
                ("textedit", "TextEdit"),
                ("preview", "Preview"),
                ("word", "Microsoft Word"),
                ("pages", "Pages"),
                ("xcode", "Xcode"),
                ("antigravity", "Antigravity"),
            ]:
                if app_kw in low:
                    with_app = app_name
                    break
            steps.append(("open_file", {"query": fname, "app": with_app}))

        # Open common macOS folders by name
        if not steps and any(w in low for w in ["thư mục", "folder", "finder"]):
            for fkw, fpath in [
                ("desktop", "~/Desktop"),
                ("downloads", "~/Downloads"),
                ("tải xuống", "~/Downloads"),
                ("documents", "~/Documents"),
                ("tài liệu", "~/Documents"),
                ("projects", "~/Projects"),
                ("ai workroom", "~/Projects/AI Workroom"),
            ]:
                if fkw in low:
                    steps.append(("open_path", {"path": fpath}))
                    break

    # 1. URL opening (e.g. "mở youtube.com", "open https://github.com", "vào youtube")
    url_match = re.search(r"(https?://[^\s]+|(?:www\.)?[a-z0-9\-]+\.(?:com|org|net|io|ai|vn|dev|edu)(?:/[^\s]*)?)", low)
    if url_match and any(w in low for w in ["mở", "open", "vào", "truy cập", "go to", "launch", "safari", "web"]):
        steps.append(("open_url", {"url": url_match.group(1)}))
    elif any(w in low for w in ["mở youtube", "open youtube", "vào youtube"]):
        steps.append(("open_url", {"url": "https://www.youtube.com"}))
    elif any(w in low for w in ["mở github", "open github", "vào github"]):
        steps.append(("open_url", {"url": "https://github.com"}))
    elif any(w in low for w in ["mở google", "open google", "vào google"]):
        steps.append(("open_url", {"url": "https://www.google.com"}))

    # 2. App opening / closing
    app_keywords = {
        "xcode": "Xcode",
        "safari": "Safari",
        "antigravity": "Antigravity",
        "claude": "Claude",
        "chatgpt": "ChatGPT",
        "zalo": "Zalo",
        "terminal": "Terminal",
        "finder": "Finder",
        "activity monitor": "Activity Monitor",
        "music": "Music",
        "notes": "Notes",
        "system settings": "System Settings",
        "tailscale": "Tailscale",
    }
    is_quit = any(w in low for w in ["đóng", "tắt app", "thoát", "quit", "close", "kill"])
    is_open = any(w in low for w in ["mở", "bật", "chạy", "open", "launch", "focus", "start"])
    for kw, app_title in app_keywords.items():
        if kw in low:
            if is_quit:
                steps.append(("quit_app", {"app": app_title}))
            elif is_open and not (kw == "safari" and steps):
                steps.append(("open_app", {"app": app_title}))

    # 3. Volume & Mute control
    vol_match = re.search(r"(?:âm lượng|volume|loa|tiếng)[^\d]{0,15}(\d{1,3})\s*%?", low)
    if not vol_match:
        vol_match = re.search(r"(?:set|chỉnh|tăng|giảm|đặt)\s+(?:âm lượng|volume|loa)\s+(?:lên|xuống|to|at)?\s*(\d{1,3})", low)
    if vol_match:
        steps.append(("set_volume", {"volume": int(vol_match.group(1))}))
    elif any(w in low for w in ["tắt tiếng", "mute", "im lặng"]):
        steps.append(("set_volume", {"volume": 0}))
    elif any(w in low for w in ["bật tiếng", "unmute", "mở tiếng", "bật loa"]):
        steps.append(("set_volume", {"volume": 65}))
    elif any(w in low for w in ["tăng âm lượng", "volume up", "lớn tiếng"]):
        cur = get_volume_state()["volume"]
        steps.append(("set_volume", {"volume": min(100, cur + 25)}))
    elif any(w in low for w in ["giảm âm lượng", "volume down", "nhỏ tiếng"]):
        cur = get_volume_state()["volume"]
        steps.append(("set_volume", {"volume": max(0, cur - 25)}))

    # 4. Notification banner on Mac (Read-aloud TTS disabled per user preference)
    notif_match = re.search(r"(?:thông báo|gửi thông báo|notify|notification|nhắn lên mac)\s*[:\"']?\s*(.+)$", raw, re.IGNORECASE)
    if notif_match:
        steps.append(("notify_mac", {"message": notif_match.group(1).strip().strip("\"'")}))

    # 6. Display sleep / wake / keep-awake
    if any(w in low for w in ["tắt màn hình", "ngủ màn hình", "sleep display", "screen off"]):
        steps.append(("sleep_display", {}))
    elif any(w in low for w in ["bật màn hình", "đánh thức màn hình", "wake display", "wake mac", "screen on"]):
        steps.append(("wake_display", {}))
    elif any(w in low for w in ["chống ngủ", "keep awake", "caffeinate", "không cho ngủ"]):
        enable = not any(w in low for w in ["tắt", "off", "disable"])
        steps.append(("toggle_keep_awake", {"enabled": enable}))

    # 7. Diagnostics / status checks
    if any(w in low for w in ["pin", "battery", "sạc"]):
        steps.append(("quick_task", {"task": "battery_status"}))
    if any(w in low for w in ["app đang chạy", "ứng dụng đang mở", "running apps", "open apps"]):
        steps.append(("quick_task", {"task": "running_apps"}))
    if any(w in low for w in ["giải phóng ram", "unload model", "free vram", "xoá ram model"]):
        steps.append(("unload_all_models", {}))
    elif any(w in low for w in ["ram", "memory", "bộ nhớ"]):
        steps.append(("quick_task", {"task": "memory_pressure"}))
    if any(w in low for w in ["ổ cứng", "ssd", "dung lượng", "disk"]):
        steps.append(("quick_task", {"task": "disk_space"}))

    return steps


async def execute_ai_automation_command(
    db,
    ollama,
    models,
    prompt: str,
    *,
    bypass_risk_gate: bool = False,
    risk_actor: str = "Local",
) -> str:
    """Uses the assigned Local Automation Model (default: qwen2.5vl:7b)
    to interpret a natural-language iPhone command and execute real actions on MacBook Pro M4 Pro."""
    clean_prompt = prompt.strip()
    if not clean_prompt:
        raise ValueError("Please enter an automation command for MacBook Pro.")

    if not bypass_risk_gate and risk_gate.detect_critical_reason(clean_prompt):
        gate = risk_gate.evaluate_gate(
            db,
            action="ai_command",
            params={"prompt": clean_prompt},
            raw_text=clean_prompt,
            source="macos_control",
            created_by=risk_actor,
        )
        if not gate["allowed"]:
            raise risk_gate.RiskApprovalRequired(gate["approval"])

    assigned_model = get_assigned_automation_model(db)
    asyncio.create_task(models.load(assigned_model))

    # 1. Instant bilingual intent parser for immediate sub-50ms macOS execution
    planned_steps: list[tuple[str, dict]] = parse_natural_macos_intent(clean_prompt)
    header = f"🤖 [Local Automation Agent · {assigned_model}]"

    if planned_steps:
        executed_logs: list[str] = []
        for act, prm in planned_steps:
            try:
                res = await _execute_primitive(
                    db,
                    ollama,
                    models,
                    act,
                    prm,
                    bypass_risk_gate=bypass_risk_gate,
                    risk_source="macos_control",
                    risk_actor=risk_actor,
                    raw_text=clean_prompt,
                )
                executed_logs.append(res)
            except risk_gate.RiskApprovalRequired:
                raise
            except Exception as e:  # noqa: BLE001
                executed_logs.append(f"⚠ {act}: {e}")
        return f"{header}\nCommand: \"{clean_prompt}\"\n\n" + "\n".join(executed_logs)

    # 2. If no direct heuristic matched, ask the assigned Local Automation Model in 48GB RAM to plan tool calls
    sys_prompt = (
        "You are the macOS Local Automation Agent running on MacBook Pro M4 Pro, controlled remotely from iPhone 16 Pro Max.\n"
        "Convert the user's request into a JSON object with keys:\n"
        '  "steps": [ {"action": "<action_name>", "params": {...}} ],\n'
        '  "summary": "<short confirmation in English or Vietnamese matching user language>"\n'
        "Available action_name values:\n"
        '- "open_app": {"app": "Xcode"|"Safari"|"Antigravity"|"Claude"|"ChatGPT"|"Zalo"|"Terminal"|"Finder"|"Activity Monitor"|"Music"|"Notes"|"System Settings"|"Tailscale"}\n'
        '- "antigravity_gui": {"section": "<conversation/project name e.g. AI Local>", "new_conversation": false, "model": "<e.g. Gemini 4 Carbon>", "prompt": "<text to paste>", "send": true}\n'
        '- "quit_app": {"app": "<AppName>"}\n'
        '- "open_url": {"url": "https://..."}\n'
        '- "open_file": {"query": "Agent.md", "app": ""}\n'
        '- "open_path": {"path": "~/Projects/AI Workroom"}\n'
        '- "set_volume": {"volume": 0..100}\n'
        '- "toggle_mute": {}\n'
        '- "say_tts": {"text": "<speech to speak on Mac speakers>"}\n'
        '- "notify_mac": {"message": "<banner text>"}\n'
        '- "play_sound": {"sound": "Glass"|"Hero"|"Ping"|"Purr"}\n'
        '- "wake_display": {}\n'
        '- "sleep_display": {}\n'
        '- "toggle_keep_awake": {"enabled": true|false}\n'
        '- "set_clipboard": {"text": "..."}\n'
        '- "get_clipboard": {}\n'
        '- "quick_task": {"task": "running_apps"|"battery_status"|"ollama_ps"|"memory_pressure"|"disk_space"|"network_info"|"top_processes"}\n'
        '- "run_shell": {"command": "<safe shell command>"}\n'
        "Return ONLY valid JSON."
    )

    llm_summary = ""
    try:
        await models.ensure(assigned_model)
        models.acquire(assigned_model)
        try:
            opts = {"temperature": 0.1, "max_tokens": 350, "keep_alive": "30m"}
            if "deepseek-r1" not in assigned_model:
                opts["think"] = False
            raw_reply = await asyncio.wait_for(
                ollama.chat(
                    assigned_model,
                    [
                        {"role": "system", "content": sys_prompt},
                        {"role": "user", "content": clean_prompt},
                    ],
                    opts,
                ),
                timeout=25,
            )
            m = re.search(r"\{.*\}", raw_reply, re.DOTALL)
            if m:
                parsed = json.loads(m.group(0))
                llm_summary = str(parsed.get("summary") or "").strip()
                for st in parsed.get("steps", []):
                    if isinstance(st, dict) and st.get("action"):
                        act = str(st["action"]).strip()
                        prm = st.get("params") if isinstance(st.get("params"), dict) else {}
                        planned_steps.append((act, prm))
            else:
                llm_summary = raw_reply.strip()
        finally:
            models.release(assigned_model)
    except Exception as e:  # noqa: BLE001
        llm_summary = f"Local model '{assigned_model}' is warming up in 48GB RAM ({e})."

    executed_logs = []
    for act, prm in planned_steps:
        try:
            res = await _execute_primitive(
                db,
                ollama,
                models,
                act,
                prm,
                bypass_risk_gate=bypass_risk_gate,
                risk_source="macos_control",
                risk_actor=risk_actor,
                raw_text=clean_prompt,
            )
            executed_logs.append(res)
        except risk_gate.RiskApprovalRequired:
            raise
        except Exception as e:  # noqa: BLE001
            executed_logs.append(f"⚠ {act}: {e}")

    if executed_logs:
        body = "\n".join(executed_logs)
        return f"{header}\n{body}" + (f"\n\nAI Note: {llm_summary}" if llm_summary else "")

    apps = ", ".join(get_running_gui_apps())
    return (
        f"{header}\n"
        f"{llm_summary or 'Ready for macOS automation commands.'}\n"
        f"(Active Mac Apps: {apps})"
    )


async def execute_action(
    db,
    ollama,
    models,
    action: str,
    params: dict,
    client_ip: str,
    caller_device_id: str | None = None,
) -> dict:
    caller = verify_macos_control_permission(db, client_ip, caller_device_id)
    actor = caller["display_name"]

    try:
        if action == "ai_command":
            prompt = str(params.get("prompt", "")).strip()
            output = await execute_ai_automation_command(db, ollama, models, prompt, risk_actor=actor)
        else:
            output = await _execute_primitive(
                db, ollama, models, action, params, risk_source="macos_control", risk_actor=actor
            )
    except risk_gate.RiskApprovalRequired as req_err:
        st = await get_remote_status(db, ollama, client_ip, caller_device_id)
        st["approval_required"] = True
        st["pending_approval"] = req_err.approval
        st["last_output"] = (
            f"🔐 [Face ID Security Gate] {req_err.approval['title']}\n"
            f"{req_err.approval['summary']}\n\n"
            f"⏳ Waiting for iPhone 16 Pro Max Face ID confirmation (90s one-time nonce)."
        )
        return st

    db.audit(
        actor,
        f"macos.{action}",
        str(params.get("app") or params.get("task") or params.get("prompt") or "")[:120],
        output[:500],
    )
    st = await get_remote_status(db, ollama, client_ip, caller_device_id)
    st["last_output"] = output
    return st


async def execute_approved_risk_action(
    db,
    ollama,
    models,
    handoffs: dict,
    *,
    approval_id: str,
    nonce: str,
    grant_session: bool,
    client_ip: str,
    caller_device_id: str | None = None,
    signature_b64: str | None = None,
) -> dict:
    caller = verify_macos_control_permission(db, client_ip, caller_device_id)
    actor = caller["display_name"]

    approved = risk_gate.consume_approval(
        db,
        approval_id=approval_id,
        nonce=nonce,
        grant_session=grant_session,
        actor=actor,
        device_id=caller["id"],
        signature_b64=signature_b64 or "",
    )

    act = approved["action"]
    prm = approved.get("params") or {}
    if act == "ai_command":
        output = await execute_ai_automation_command(
            db, ollama, models, str(prm.get("prompt", "")), bypass_risk_gate=True, risk_actor=actor
        )
    elif act == "antigravity_bridge":
        from . import antigravity_bridge

        ag_res = await antigravity_bridge.dispatch_command(
            db,
            handoffs,
            prompt=str(prm.get("prompt", "")),
            model=str(prm.get("model") or "flash"),
            wait_for_completion=True,
            timeout_seconds=80.0,
        )
        output = ag_res.get("output") or "✔ Antigravity command executed after Face ID approval."
    elif act == "antigravity_action":
        from . import antigravity_bridge

        ag_res = await antigravity_bridge.execute_action(
            db, handoffs, action=str(prm.get("bridge_action", "")), params=prm.get("bridge_params") or {}
        )
        output = ag_res.get("output") or "✔ Antigravity bridge action executed after Face ID approval."
    else:
        output = await _execute_primitive(
            db, ollama, models, act, prm, bypass_risk_gate=True, risk_source=approved["source"], risk_actor=actor
        )

    risk_gate.record_approval_result(db, approval_id, output)
    st = await get_remote_status(db, ollama, client_ip, caller_device_id)
    st["last_output"] = output
    return {
        "approved": True,
        "approval": approved,
        "output": output,
        "risk_status": risk_gate.list_approvals(db),
        "macos_status": st,
    }


async def panic_lock_mac(db, ollama, client_ip: str, caller_device_id: str | None = None) -> dict:
    caller = verify_macos_control_permission(db, client_ip, caller_device_id)
    actor = caller["display_name"]
    lockdown = risk_gate.panic_lockdown(db, actor=actor)
    lock_msg = await _execute_primitive(db, ollama, None, "lock_mac", {}, bypass_risk_gate=True, risk_actor=actor)
    st = await get_remote_status(db, ollama, client_ip, caller_device_id)
    st["last_output"] = (
        f"🚨 [PANIC LOCK ACTIVATED]\n"
        f"• Revoked Antigravity Face ID Pass\n"
        f"• Cancelled {lockdown['denied_pending_count']} pending approval(s)\n"
        f"• {lock_msg}"
    )
    return {
        "locked": True,
        **lockdown,
        "risk_status": risk_gate.list_approvals(db),
        "macos_status": st,
    }
