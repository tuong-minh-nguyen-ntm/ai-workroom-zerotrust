"""Tailscale connection & user management with strict Admin Policy:
ONLY 'MacBook Pro M4 Pro' (host) and 'iPhone 16 Pro Max' (id n2dVtrEv6s11CNTRL / 16prm) have Administrator rights
and permission to manually turn Tailscale ON or OFF."""
import ipaddress
import json
import os
import shutil
import socket
import subprocess
from pathlib import Path

SELF_KEY = "macbook-pro-m4-pro"
IPHONE_ADMIN_KEY = "n2dVtrEv6s11CNTRL"

DEFAULT_KNOWN_USERS = {
    SELF_KEY: {
        "id": SELF_KEY,
        "display_name": "MacBook Pro M4 Pro",
        "device_model": "MacBook Pro M4 Pro (48GB)",
        "os": "macOS",
        "role": "admin",
        "is_self": True,
    },
    IPHONE_ADMIN_KEY: {
        "id": IPHONE_ADMIN_KEY,
        "display_name": "iPhone 16 Pro Max (16prm)",
        "device_model": "iPhone 16 Pro Max",
        "os": "iOS",
        "role": "admin",
        "is_self": False,
    },
    "nuz49r8KVR11CNTRL": {
        "id": "nuz49r8KVR11CNTRL",
        "display_name": "Thịnh",
        "device_model": "Galaxy Note9",
        "os": "android",
        "role": "member",
        "is_self": False,
    },
    "nYvn8MNyYy11CNTRL": {
        "id": "nYvn8MNyYy11CNTRL",
        "display_name": "Huy",
        "device_model": "MacBook Air",
        "os": "macOS",
        "role": "member",
        "is_self": False,
    },
}

LEGACY_NAMES_PATH = Path.home() / "Project" / "Aiapp" / "my_ai_app" / "tailscale_device_names.json"


def find_cli() -> str | None:
    for candidate in (
        "/usr/local/bin/tailscale",
        "/opt/homebrew/bin/tailscale",
        "/Applications/Tailscale.app/Contents/MacOS/Tailscale",
        shutil.which("tailscale"),
    ):
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:  # noqa: BLE001
        return "127.0.0.1"


def is_tailscale_or_local_ip(ip_str: str) -> bool:
    """Allow loopback, private LAN, and Tailscale CGNAT (100.64.0.0/10) / ULA (fd7a:115c:a1e0::/48)."""
    clean = (ip_str or "").split("%")[0].strip()
    if clean in ("127.0.0.1", "::1", "localhost", "testclient"):
        return True
    try:
        addr = ipaddress.ip_address(clean)
        return (
            addr.is_loopback
            or addr.is_private
            or addr in ipaddress.ip_network("100.64.0.0/10")
            or addr in ipaddress.ip_network("fd7a:115c:a1e0::/48")
        )
    except ValueError:
        return False


def is_strict_admin(device_id: str, hostname: str = "", display_name: str = "", is_self: bool = False) -> bool:
    """STRICT POLICY: Only MacBook Pro M4 Pro and iPhone 16 Pro Max are administrators."""
    if is_self or device_id in (SELF_KEY, "nJBwfzyJTC11CNTRL"):
        return True
    if device_id == IPHONE_ADMIN_KEY:
        return True
    combined = f"{device_id} {hostname} {display_name}".lower()
    if any(k in combined for k in ("16prm", "iphone 16 pro max", "iphone-16-pro-max", "iphone16promax")):
        return True
    if "macbook" in combined and "m4" in combined:
        return True
    return False


def _load_saved_users(db) -> dict[str, dict]:
    saved = db.get_setting("tailscale_users")
    if not saved:
        saved = {k: dict(v) for k, v in DEFAULT_KNOWN_USERS.items()}
        if LEGACY_NAMES_PATH.is_file():
            try:
                raw = json.loads(LEGACY_NAMES_PATH.read_text("utf-8"))
                names = raw.get("names", raw) if isinstance(raw, dict) else {}
                for did, label in names.items():
                    if did not in saved:
                        saved[did] = {
                            "id": did,
                            "display_name": str(label),
                            "device_model": "iPhone 16 Pro Max" if str(label).lower() == "16prm" else "Tailscale Peer",
                            "os": "iOS" if str(label).lower() == "16prm" else "Peer",
                            "is_self": False,
                        }
            except Exception:  # noqa: BLE001
                pass
        db.set_setting("tailscale_users", saved)
    # Remove duplicate raw self ID if present
    if "nJBwfzyJTC11CNTRL" in saved and SELF_KEY in saved:
        saved.pop("nJBwfzyJTC11CNTRL", None)
    for did, u in saved.items():
        if did in DEFAULT_KNOWN_USERS and u.get("device_model") in (None, "", "Client Device"):
            u["device_model"] = DEFAULT_KNOWN_USERS[did]["device_model"]
        admin = is_strict_admin(did, u.get("hostname", ""), u.get("display_name", ""), bool(u.get("is_self")))
        u["role"] = "admin" if admin else "member"
        u["can_toggle_tailscale"] = admin
    return saved


def _run_cli(*args: str, timeout: float = 8.0) -> subprocess.CompletedProcess:
    cli = find_cli()
    if not cli:
        raise FileNotFoundError("Chưa cài đặt Tailscale CLI trên máy.")
    env = {**os.environ, "TAILSCALE_BE_CLI": "1"}
    return subprocess.run([cli, *args], capture_output=True, text=True, timeout=timeout, env=env)


def get_status(db, client_ip: str = "127.0.0.1", simulated_device_id: str | None = None) -> dict:
    cli = find_cli()
    users_map = _load_saved_users(db)
    lan_ip = get_lan_ip()
    manual_pref = db.get_setting("tailscale_manual_enabled", True)

    live_peers: dict[str, dict] = {}
    cli_available = bool(cli)
    running = False
    backend_state = "NotInstalled" if not cli else "Stopped"
    tailscale_ip = None
    cli_error = None

    if cli:
        try:
            r = _run_cli("status", "--json", timeout=5.0)
            if r.returncode == 0 and r.stdout.strip():
                data = json.loads(r.stdout)
                backend_state = str(data.get("BackendState") or "Unknown")
                running = backend_state.lower() == "running"
                self_node = data.get("Self") or {}
                if self_node:
                    ips = [str(ip).split("/")[0] for ip in (self_node.get("TailscaleIPs") or [])]
                    tailscale_ip = ips[0] if ips else None
                    live_peers[SELF_KEY] = {
                        "node_id": self_node.get("ID") or SELF_KEY,
                        "hostname": self_node.get("HostName") or "MacBook Pro M4 Pro",
                        "dns_name": (self_node.get("DNSName") or "").rstrip("."),
                        "ips": ips + ([lan_ip] if lan_ip not in ips else []),
                        "os": self_node.get("OS") or "macOS",
                        "online": running,
                        "is_self": True,
                    }
                for peer in (data.get("Peer") or {}).values():
                    pid = str(peer.get("ID") or peer.get("PublicKey") or peer.get("HostName") or "")
                    if not pid:
                        continue
                    p_ips = [str(ip).split("/")[0] for ip in (peer.get("TailscaleIPs") or [])]
                    live_peers[pid] = {
                        "node_id": pid,
                        "hostname": peer.get("HostName") or pid,
                        "dns_name": (peer.get("DNSName") or "").rstrip("."),
                        "ips": p_ips,
                        "os": peer.get("OS") or "Peer",
                        "online": bool(peer.get("Online")) and running,
                        "is_self": False,
                    }
            else:
                cli_error = (r.stderr or r.stdout or f"Exit {r.returncode}").strip()
        except Exception as e:  # noqa: BLE001
            cli_error = str(e)

    all_ids = list(dict.fromkeys([*users_map.keys(), *live_peers.keys()]))
    devices = []
    for did in all_ids:
        saved = users_map.get(did, {"id": did, "display_name": did})
        live = live_peers.get(did, {})
        is_self = bool(saved.get("is_self") or live.get("is_self") or did == SELF_KEY)
        hostname = live.get("hostname") or saved.get("hostname") or ("MacBook Pro M4 Pro" if is_self else did)
        disp = saved.get("display_name") or hostname
        admin = is_strict_admin(did, hostname, disp, is_self)
        ips = live.get("ips") or saved.get("ips") or ([lan_ip, "127.0.0.1"] if is_self else [])
        online = live["online"] if "online" in live else (True if is_self else False)
        model_label = saved.get("device_model")
        if not model_label or model_label == "Client Device":
            model_label = "MacBook Pro M4 Pro" if is_self else ("iPhone 16 Pro Max" if admin else hostname)
        devices.append({
            "id": did,
            "display_name": disp,
            "device_model": model_label,
            "hostname": hostname,
            "dns_name": live.get("dns_name") or saved.get("dns_name") or "",
            "ips": ips,
            "os": live.get("os") or saved.get("os") or ("macOS" if is_self else "Client"),
            "online": online,
            "is_self": is_self,
            "role": "admin" if admin else "member",
            "is_admin": admin,
            "can_toggle_tailscale": admin,
            "blocked": bool(saved.get("blocked", False)) and not admin,
        })

    # Identify caller:
    # 1. If a real remote Tailscale peer IP connects (not loopback/host LAN), always use their real IP identity!
    # 2. If calling from host machine (loopback / host LAN / host Tailscale IP), allow simulated_device_id preview.
    clean_ip = (client_ip or "127.0.0.1").split("%")[0]
    self_dev = next((d for d in devices if d["is_self"]), None)
    host_ips = {"127.0.0.1", "::1", "localhost", "testclient", lan_ip, *(self_dev["ips"] if self_dev else [])}
    caller_device = None
    if clean_ip in host_ips and simulated_device_id:
        caller_device = next((d for d in devices if d["id"] == simulated_device_id), None)
    if not caller_device:
        for d in devices:
            if clean_ip in d["ips"] or (d["is_self"] and clean_ip in host_ips):
                caller_device = d
                break

    caller_is_admin = bool(caller_device and caller_device["is_admin"])
    caller_blocked = bool(caller_device and caller_device.get("blocked"))
    return {
        "cli_available": cli_available,
        "cli_path": cli,
        "running": running,
        "manual_state": running if cli_available else manual_pref,
        "backend_state": backend_state,
        "lan_ip": lan_ip,
        "tailscale_ip": tailscale_ip,
        "workroom_tailscale_url": f"http://{tailscale_ip}:4173" if tailscale_ip else None,
        "online_count": sum(1 for d in devices if d["online"]),
        "admin_policy": "Chỉ MacBook Pro M4 Pro và iPhone 16 Pro Max có quyền Quản trị viên được bật/tắt thủ công Tailscale.",
        "allowed_admins": ["MacBook Pro M4 Pro", "iPhone 16 Pro Max"],
        "caller": {
            "ip": client_ip,
            "device_id": caller_device["id"] if caller_device else "unknown",
            "display_name": caller_device["display_name"] if caller_device else f"Tailscale Client ({clean_ip})",
            "is_admin": caller_is_admin,
            "is_host": clean_ip in host_ips,
            "can_toggle_tailscale": caller_is_admin,
            "blocked": caller_blocked,
        },
        "devices": devices,
        "error": cli_error,
    }


def toggle_tailscale(db, desired_on: bool, client_ip: str = "127.0.0.1", caller_device_id: str | None = None) -> dict:
    """Turn Tailscale ON or OFF manually. Strictly enforces that caller is MacBook Pro M4 Pro or iPhone 16 Pro Max."""
    status = get_status(db, client_ip=client_ip, simulated_device_id=caller_device_id)
    if not status["caller"]["is_admin"]:
        raise PermissionError(
            "Từ chối truy cập (403): Chỉ Quản trị viên (MacBook Pro M4 Pro hoặc iPhone 16 Pro Max) mới có quyền bật hoặc tắt thủ công Tailscale."
        )
    actor_name = status["caller"]["display_name"]
    cli = find_cli()
    db.set_setting("tailscale_manual_enabled", bool(desired_on))
    if not cli:
        db.audit(actor_name, f"tailscale.manual_{'on' if desired_on else 'off'}", "tailscale", "CLI not found")
        updated = get_status(db, client_ip=client_ip, simulated_device_id=caller_device_id)
        updated["notice"] = f"Đã ghi nhận lệnh {'BẬT' if desired_on else 'TẮT'} từ Quản trị viên ({actor_name})."
        return updated

    action = "up" if desired_on else "down"
    r = _run_cli(action, timeout=15.0)
    db.audit(actor_name, f"tailscale.{action}", "tailscale", f"rc={r.returncode}")
    updated = get_status(db, client_ip=client_ip, simulated_device_id=caller_device_id)
    if r.returncode != 0:
        err_msg = (r.stderr or r.stdout or f"tailscale {action} exited {r.returncode}").strip()
        updated["notice"] = f"Lệnh `tailscale {action}` trả về cảnh báo: {err_msg}"
    else:
        updated["notice"] = f"Quản trị viên ({actor_name}) đã {'BẬT' if desired_on else 'TẮT'} kết nối Tailscale thành công."
    return updated


def update_user(db, target_id: str, patch: dict, client_ip: str = "127.0.0.1", caller_device_id: str | None = None) -> dict:
    status = get_status(db, client_ip=client_ip, simulated_device_id=caller_device_id)
    if not status["caller"]["is_admin"]:
        raise PermissionError("Chỉ Quản trị viên (MacBook Pro M4 Pro hoặc iPhone 16 Pro Max) mới được chỉnh sửa người dùng.")
    users = _load_saved_users(db)
    cur = users.get(target_id, {"id": target_id, "display_name": target_id, "is_self": False})
    if "display_name" in patch and str(patch["display_name"]).strip():
        cur["display_name"] = str(patch["display_name"]).strip()[:80]
    if "device_model" in patch and str(patch["device_model"]).strip():
        cur["device_model"] = str(patch["device_model"]).strip()[:80]
    if "ips" in patch and isinstance(patch["ips"], list):
        cur["ips"] = [str(x).strip() for x in patch["ips"] if str(x).strip()]
    admin = is_strict_admin(target_id, cur.get("hostname", ""), cur.get("display_name", ""), bool(cur.get("is_self")))
    if "blocked" in patch and not admin:
        cur["blocked"] = bool(patch["blocked"])
    cur["role"] = "admin" if admin else "member"
    cur["can_toggle_tailscale"] = admin
    users[target_id] = cur
    db.set_setting("tailscale_users", users)
    db.audit(status["caller"]["display_name"], "tailscale.user.update", target_id, json.dumps(cur, ensure_ascii=False))
    return get_status(db, client_ip=client_ip, simulated_device_id=caller_device_id)


def delete_user(db, target_id: str, client_ip: str = "127.0.0.1", caller_device_id: str | None = None) -> dict:
    status = get_status(db, client_ip=client_ip, simulated_device_id=caller_device_id)
    if not status["caller"]["is_admin"]:
        raise PermissionError("Chỉ Quản trị viên mới được xoá người dùng.")
    users = _load_saved_users(db)
    target = users.get(target_id)
    if target and is_strict_admin(target_id, target.get("hostname", ""), target.get("display_name", ""), bool(target.get("is_self"))):
        raise ValueError("Không thể xoá thiết bị Quản trị viên gốc (MacBook Pro M4 Pro / iPhone 16 Pro Max).")
    users.pop(target_id, None)
    db.set_setting("tailscale_users", users)
    db.audit(status["caller"]["display_name"], "tailscale.user.delete", target_id)
    return get_status(db, client_ip=client_ip, simulated_device_id=caller_device_id)
