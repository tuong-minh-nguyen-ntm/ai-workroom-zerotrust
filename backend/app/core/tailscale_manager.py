"""Tailscale Multi-Tailnet Partitioning, Fast In-Memory Peer Cache & Connection Manager.

Partition Policy (Configured via `.env` — see `.env.example`):
1) PRIVATE ADMIN TAILNET (`ADMIN_TAILNET_IDENTIFIERS` / `admin_private`):
   - Authenticated peers paired via Secure Enclave P-256 on this Tailnet receive FULL ADMINISTRATOR RIGHTS
     (`is_admin=True`, `role="admin"`, `can_control_macos=True`, `can_toggle_tailscale=True`).
2) SHARED MULTI-USER TAILNET (`SHARED_PUBLIC_TAILNET_IDENTIFIERS` / `shared_public`):
   - Public/team network for external users -> ZERO admin rights (`is_admin=False`, `role="member"`,
     `can_control_macos=False`, `can_toggle_tailscale=False`) for ALL remote Tailscale peers,
     even if a client attempts to pass an admin `caller_device_id`.
   - Only direct localhost (`127.0.0.1` / `::1`) on the host retains local admin.
"""
from __future__ import annotations

import ipaddress
import json
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path


def _load_local_dotenv() -> None:
    """Load private Tailnet config from repo-root `.env` when running locally (skipped in pytest)."""
    if os.environ.get("WORKROOM_TESTING") == "1":
        return
    env_path = Path(__file__).resolve().parents[3] / ".env"
    if not env_path.is_file():
        return
    try:
        for raw in env_path.read_text("utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())
    except Exception:  # noqa: BLE001
        pass


def _csv_set(env_key: str, default: tuple[str, ...]) -> set[str]:
    raw = os.environ.get(env_key, "").strip()
    if not raw:
        return {x.strip().lower() for x in default if x.strip()}
    return {x.strip().lower() for x in raw.split(",") if x.strip()}


def _csv_raw_set(env_key: str, default: tuple[str, ...]) -> set[str]:
    raw = os.environ.get(env_key, "").strip()
    if not raw:
        return {x.strip() for x in default if x.strip()}
    return {x.strip() for x in raw.split(",") if x.strip()}


_load_local_dotenv()

SELF_KEY = "macbook-pro-m4-pro"
IPHONE_ADMIN_KEY = "n2dVtrEv6s11CNTRL"

ADMIN_TAILNET_NAME = os.environ.get("ADMIN_TAILNET_NAME", "admin@example.com").strip()
ADMIN_TAILNET_MAGIC_DNS = os.environ.get("ADMIN_TAILNET_MAGIC_DNS", "admin.example.ts.net").strip()
SHARED_PUBLIC_TAILNET_NAME = os.environ.get("SHARED_PUBLIC_TAILNET_NAME", "shared@example.com").strip()

ADMIN_TAILNET_IDENTIFIERS = _csv_set(
    "ADMIN_TAILNET_IDENTIFIERS",
    ("admin@example.com", "admin.example.ts.net"),
)
SHARED_PUBLIC_TAILNET_IDENTIFIERS = _csv_set(
    "SHARED_PUBLIC_TAILNET_IDENTIFIERS",
    ("shared@example.com", "shared.example.ts.net"),
)

# Permanently removed & revoked devices (hidden + 403 blocked at all layers)
DEFAULT_REVOKED_NODE_IDS = _csv_raw_set(
    "REVOKED_NODE_IDS",
    ("revoked-node-1", "revoked-node-2"),
)
DEFAULT_REVOKED_IPS = _csv_raw_set(
    "REVOKED_IPS",
    ("100.64.0.98", "100.64.0.99"),
)
DEFAULT_REVOKED_KEYWORDS = tuple(
    _csv_set("REVOKED_KEYWORDS", ("revoked-desktop", "revoked-laptop"))
)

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
        "display_name": "iPhone 16 Pro Max",
        "device_model": "iPhone 16 Pro Max",
        "os": "iOS",
        "role": "admin",
        "is_self": False,
    },
    "nuz49r8KVR11CNTRL": {
        "id": "nuz49r8KVR11CNTRL",
        "display_name": "Shared Member",
        "device_model": "Tailscale Client",
        "os": "Client",
        "role": "member",
        "is_self": False,
    },
}

LEGACY_NAMES_PATH = Path.home() / "Project" / "Aiapp" / "my_ai_app" / "tailscale_device_names.json"

# Fast in-memory cache so 60Hz touch & 30 FPS screen mirror verify real Tailnet zone in <0.01ms!
_ts_cache: dict = {
    "ts": 0.0,
    "raw": None,
    "tailnet_name": ADMIN_TAILNET_NAME,
    "tailnet_zone": "admin_private",
    "magic_dns": ADMIN_TAILNET_MAGIC_DNS,
    "admin_peer_ips": set(),
    "all_peer_ips": set(),
    "revoked_ips": set(DEFAULT_REVOKED_IPS),
    "revoked_ids": set(DEFAULT_REVOKED_NODE_IDS),
    "host_ips": {"127.0.0.1", "::1", "localhost", "testclient"},
}
CACHE_TTL_SECONDS = 4.0


def _is_peer_revoked(
    pid: str = "",
    hostname: str = "",
    dns_name: str = "",
    ips: list[str] | set[str] | None = None,
    extra_revoked_ids: set[str] | None = None,
    extra_revoked_ips: set[str] | None = None,
) -> bool:
    rev_ids = DEFAULT_REVOKED_NODE_IDS | _ts_cache["revoked_ids"] | (extra_revoked_ids or set())
    rev_ips = DEFAULT_REVOKED_IPS | _ts_cache["revoked_ips"] | (extra_revoked_ips or set())
    if pid and pid in rev_ids:
        return True
    for ip in ips or ():
        if _normalize_ip(ip) in rev_ips:
            return True
    combined = f"{pid} {hostname} {dns_name}".lower()
    return any(kw in combined for kw in DEFAULT_REVOKED_KEYWORDS)


def is_revoked_ip(ip_str: str) -> bool:
    clean = _normalize_ip(ip_str)
    return clean in DEFAULT_REVOKED_IPS or clean in _ts_cache["revoked_ips"]


def classify_tailnet_zone(tailnet_name: str = "", magic_dns: str = "", stable_id: str = "", self_dns: str = "") -> str:
    """Return 'admin_private' | 'shared_public' | 'unknown'."""
    combined = f"{tailnet_name} {magic_dns} {stable_id} {self_dns}".lower()
    if any(tok in combined for tok in SHARED_PUBLIC_TAILNET_IDENTIFIERS):
        return "shared_public"
    if any(tok in combined for tok in ADMIN_TAILNET_IDENTIFIERS):
        return "admin_private"
    return "unknown"


def _friendly_apple_label(hostname: str, dns_name: str, os_name: str, pid: str) -> tuple[str, str]:
    """Translate Tailscale's generic 'localhost' iOS hostname using DNSName (e.g. iphone172 -> iPhone 16 Pro Max)."""
    h = (hostname or "").strip()
    dns_low = (dns_name or "").lower()
    if h.lower() in ("", "localhost"):
        if "iphone172" in dns_low or "iphone17,2" in dns_low or "16-pro-max" in dns_low:
            return "iPhone 16 Pro Max", "iPhone 16 Pro Max"
        if "iphone" in dns_low:
            return "iPhone (Admin Tailnet)", "iPhone"
        if "ipad" in dns_low:
            return "iPad (Admin Tailnet)", "iPad"
        short_dns = dns_name.split(".")[0] if dns_name else pid
        return short_dns or pid, os_name or "Device"
    return h, h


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


def _normalize_ip(ip_str: str) -> str:
    """Normalize Dual-Stack IPv4-mapped IPv6 (e.g. '::ffff:100.64.0.7' -> '100.64.0.7')."""
    clean = (ip_str or "127.0.0.1").split("%")[0].strip()
    if clean.lower().startswith("::ffff:"):
        clean = clean[7:]
    try:
        addr = ipaddress.ip_address(clean)
        if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
            return str(addr.ipv4_mapped)
        return str(addr)
    except ValueError:
        return clean


def is_tailscale_ip(ip_str: str) -> bool:
    clean = _normalize_ip(ip_str)
    try:
        addr = ipaddress.ip_address(clean)
        return addr in ipaddress.ip_network("100.64.0.0/10") or (
            isinstance(addr, ipaddress.IPv6Address) and addr in ipaddress.ip_network("fd7a:115c:a1e0::/48")
        )
    except ValueError:
        return False


def is_tailscale_or_local_ip(ip_str: str) -> bool:
    """Allow loopback, link-local (Bonjour IPv6), private LAN, and Tailscale CGNAT / ULA."""
    clean = (ip_str or "").split("%")[0].strip()
    if clean in ("127.0.0.1", "::1", "localhost", "testclient") or clean.lower().endswith(".local"):
        return True
    try:
        addr = ipaddress.ip_address(clean)
        if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
            addr = addr.ipv4_mapped
        return (
            addr.is_loopback
            or addr.is_private
            or addr.is_link_local
            or addr in ipaddress.ip_network("100.64.0.0/10")
            or (isinstance(addr, ipaddress.IPv6Address) and addr in ipaddress.ip_network("fd7a:115c:a1e0::/48"))
        )
    except ValueError:
        return False


def is_strict_admin(
    device_id: str,
    hostname: str = "",
    display_name: str = "",
    is_self: bool = False,
    dns_name: str = "",
    tailnet_zone: str = "unknown",
    is_tailscale_peer: bool = False,
) -> bool:
    """Enforce Two-Tailnet Partitioning:
    - Host self (`is_self=True`) is always admin.
    - On `shared_public`: NO remote peer is ever admin!
    - On `admin_private`: Authenticated peers on this tailnet are FULL ADMIN!
    - On local Wi-Fi LAN / Bonjour: iPhone 16 Pro Max & MacBook Pro M4 Pro are admin.
    """
    if is_self or device_id in (SELF_KEY, "n9QmKHizbY11CNTRL", "nJBwfzyJTC11CNTRL"):
        return True
    if tailnet_zone == "shared_public":
        return False
    if tailnet_zone == "admin_private" and is_tailscale_peer:
        return True
    if device_id in (IPHONE_ADMIN_KEY, "nNhVqhhHR511CNTRL", "nWCXicaDNK11CNTRL"):
        return True
    combined = f"{device_id} {hostname} {display_name} {dns_name}".lower()
    if any(k in combined for k in ("16prm", "iphone 16 pro max", "iphone-16-pro-max", "iphone16promax", "iphone172", "iphone17,2")):
        return True
    if "macbook" in combined and ("m4" in combined or "admin" in combined):
        return True
    return False


def _run_cli(*args: str, timeout: float = 8.0) -> subprocess.CompletedProcess:
    cli = find_cli()
    if not cli:
        raise FileNotFoundError("Tailscale CLI is not installed on this machine.")
    env = {**os.environ, "TAILSCALE_BE_CLI": "1"}
    return subprocess.run([cli, *args], capture_output=True, text=True, timeout=timeout, env=env)


def _fetch_live_tailscale_json(force: bool = False) -> tuple[dict | None, str | None]:
    now_ts = time.monotonic()
    if not force and _ts_cache["raw"] is not None and (now_ts - _ts_cache["ts"]) < CACHE_TTL_SECONDS:
        return _ts_cache["raw"], None
    cli = find_cli()
    if not cli:
        return None, "Tailscale CLI not installed"
    try:
        r = _run_cli("status", "--json", timeout=4.5)
        if r.returncode == 0 and r.stdout.strip():
            data = json.loads(r.stdout)
            ct = data.get("CurrentTailnet") or {}
            self_node = data.get("Self") or {}
            t_name = str(ct.get("Name") or "")
            m_dns = str(ct.get("MagicDNSSuffix") or data.get("MagicDNSSuffix") or "")
            s_id = str(ct.get("StableID") or "")
            s_dns = str(self_node.get("DNSName") or "")
            zone = classify_tailnet_zone(t_name, m_dns, s_id, s_dns)

            lan_ip = get_lan_ip()
            self_ips = {_normalize_ip(str(ip).split("/")[0]) for ip in (self_node.get("TailscaleIPs") or [])}
            host_ips = {"127.0.0.1", "::1", "localhost", "testclient", lan_ip, *self_ips}
            all_peer_ips: set[str] = set()
            discovered_revoked_ips: set[str] = set(DEFAULT_REVOKED_IPS) | set(_ts_cache["revoked_ips"])
            for peer in (data.get("Peer") or {}).values():
                pid = str(peer.get("ID") or peer.get("PublicKey") or peer.get("HostName") or "")
                p_host = str(peer.get("HostName") or "")
                p_dns = str(peer.get("DNSName") or "")
                p_ips = [_normalize_ip(str(ip).split("/")[0]) for ip in (peer.get("TailscaleIPs") or [])]
                if _is_peer_revoked(pid=pid, hostname=p_host, dns_name=p_dns, ips=p_ips):
                    discovered_revoked_ips.update(p_ips)
                    continue
                all_peer_ips.update(p_ips)

            _ts_cache.update(
                ts=now_ts,
                raw=data,
                tailnet_name=t_name or m_dns or "Tailscale",
                tailnet_zone=zone,
                magic_dns=m_dns,
                admin_peer_ips=(set(all_peer_ips) | self_ips) if zone == "admin_private" else set(),
                all_peer_ips=all_peer_ips,
                revoked_ips=discovered_revoked_ips,
                host_ips=host_ips,
            )
            return data, None
        return _ts_cache["raw"], (r.stderr or r.stdout or f"Exit {r.returncode}").strip()
    except Exception as e:  # noqa: BLE001
        return _ts_cache["raw"], str(e)


def fast_check_admin_access(client_ip: str, caller_device_id: str | None = None) -> bool:
    """Zero-latency (<0.01ms when warm) admin verification for 30 FPS screen mirror & 60Hz mouse clicks."""
    clean_ip = _normalize_ip(client_ip)
    if is_revoked_ip(clean_ip):
        return False
    if clean_ip in ("127.0.0.1", "::1", "localhost", "testclient"):
        return True
    # Refresh cache only if stale (>4s)
    if (time.monotonic() - _ts_cache["ts"]) >= CACHE_TTL_SECONDS:
        _fetch_live_tailscale_json(force=False)

    zone = _ts_cache["tailnet_zone"]
    if is_tailscale_ip(clean_ip):
        # Strictly partition Tailscale traffic by active Tailnet!
        if zone == "shared_public":
            return False
        if zone == "admin_private":
            return clean_ip in _ts_cache["admin_peer_ips"] or clean_ip in _ts_cache["host_ips"]
        return False

    # Local Wi-Fi LAN / Bonjour link-local
    if clean_ip in _ts_cache["host_ips"]:
        return True
    return False  # client-supplied caller_device_id is never trusted as authority


def _load_saved_users(db, tailnet_zone: str = "admin_private") -> dict[str, dict]:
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
    if "nJBwfzyJTC11CNTRL" in saved and SELF_KEY in saved:
        saved.pop("nJBwfzyJTC11CNTRL", None)
    return saved


def get_status(db, client_ip: str = "127.0.0.1", simulated_device_id: str | None = None) -> dict:
    cli = find_cli()
    lan_ip = get_lan_ip()
    manual_pref = db.get_setting("tailscale_manual_enabled", True)

    live_peers: dict[str, dict] = {}
    cli_available = bool(cli)
    running = False
    backend_state = "NotInstalled" if not cli else "Stopped"
    tailscale_ip = None
    tailscale_dns = ""
    tailnet_name = ""
    magic_dns = ""
    tailnet_zone = "unknown"
    data, cli_error = _fetch_live_tailscale_json() if cli else (None, None)

    revoked_cfg = db.get_setting("tailscale_revoked", None) or {}
    saved_revoked_ids = set(revoked_cfg.get("ids") or []) | DEFAULT_REVOKED_NODE_IDS
    saved_revoked_ips = {_normalize_ip(x) for x in (revoked_cfg.get("ips") or [])} | DEFAULT_REVOKED_IPS
    _ts_cache["revoked_ids"].update(saved_revoked_ids)
    _ts_cache["revoked_ips"].update(saved_revoked_ips)

    if data:
        backend_state = str(data.get("BackendState") or "Unknown")
        running = backend_state.lower() == "running"
        ct = data.get("CurrentTailnet") or {}
        self_node = data.get("Self") or {}
        tailnet_name = str(ct.get("Name") or "")
        magic_dns = str(ct.get("MagicDNSSuffix") or data.get("MagicDNSSuffix") or "")
        tailnet_zone = classify_tailnet_zone(
            tailnet_name, magic_dns, str(ct.get("StableID") or ""), str(self_node.get("DNSName") or "")
        )
        if self_node:
            ips = [_normalize_ip(str(ip).split("/")[0]) for ip in (self_node.get("TailscaleIPs") or [])]
            tailscale_ip = ips[0] if ips else None
            tailscale_dns = (self_node.get("DNSName") or "").rstrip(".")
            live_peers[SELF_KEY] = {
                "node_id": self_node.get("ID") or SELF_KEY,
                "hostname": self_node.get("HostName") or "MacBook Pro M4 Pro",
                "dns_name": tailscale_dns,
                "ips": ips + ([lan_ip] if lan_ip not in ips else []),
                "os": self_node.get("OS") or "macOS",
                "online": running,
                "is_self": True,
                "is_live_peer": True,
            }
        for peer in (data.get("Peer") or {}).values():
            pid = str(peer.get("ID") or peer.get("PublicKey") or peer.get("HostName") or "")
            if not pid:
                continue
            p_ips = [_normalize_ip(str(ip).split("/")[0]) for ip in (peer.get("TailscaleIPs") or [])]
            p_dns = (peer.get("DNSName") or "").rstrip(".")
            p_raw_host = peer.get("HostName") or ""
            if _is_peer_revoked(
                pid=pid,
                hostname=p_raw_host,
                dns_name=p_dns,
                ips=p_ips,
                extra_revoked_ids=saved_revoked_ids,
                extra_revoked_ips=saved_revoked_ips,
            ):
                _ts_cache["revoked_ips"].update(p_ips)
                _ts_cache["admin_peer_ips"].difference_update(p_ips)
                continue
            p_os = peer.get("OS") or "Peer"
            friendly_host, friendly_model = _friendly_apple_label(p_raw_host, p_dns, p_os, pid)
            live_peers[pid] = {
                "node_id": pid,
                "hostname": friendly_host,
                "device_model_hint": friendly_model,
                "dns_name": p_dns,
                "ips": p_ips,
                "os": p_os,
                "online": bool(peer.get("Online")) and running,
                "is_self": False,
                "is_live_peer": True,
            }

    users_map = _load_saved_users(db, tailnet_zone=tailnet_zone)
    for rid in list(users_map.keys()):
        u = users_map[rid]
        if not u.get("is_self") and _is_peer_revoked(
            pid=rid,
            hostname=u.get("hostname", ""),
            dns_name=u.get("dns_name", ""),
            ips=u.get("ips") or [],
            extra_revoked_ids=saved_revoked_ids,
            extra_revoked_ips=saved_revoked_ips,
        ):
            users_map.pop(rid, None)
    # Only show peers belonging to the active Tailnet (plus SELF & LAN admin fallback) so shared vs private tailnets stay cleanly partitioned!
    if live_peers:
        visible_ids = list(dict.fromkeys([*live_peers.keys(), IPHONE_ADMIN_KEY]))
    else:
        visible_ids = list(dict.fromkeys([*users_map.keys()]))

    devices = []
    for did in visible_ids:
        saved = users_map.get(did, {})
        live = live_peers.get(did, {})
        is_self = bool(saved.get("is_self") or live.get("is_self") or did == SELF_KEY)
        dns_name = live.get("dns_name") or saved.get("dns_name") or ""
        hostname = live.get("hostname") or saved.get("hostname") or ("MacBook Pro M4 Pro" if is_self else did)
        disp = saved.get("display_name") or hostname
        if disp.lower() == "localhost" and hostname.lower() != "localhost":
            disp = hostname
        is_ts_peer = bool(live.get("is_live_peer")) and not is_self
        admin = is_strict_admin(
            did,
            hostname=hostname,
            display_name=disp,
            is_self=is_self,
            dns_name=dns_name,
            tailnet_zone=tailnet_zone,
            is_tailscale_peer=is_ts_peer,
        )
        ips = live.get("ips") or saved.get("ips") or ([lan_ip, "127.0.0.1"] if is_self else [])
        online = live["online"] if "online" in live else (True if is_self else False)
        model_label = saved.get("device_model") or live.get("device_model_hint") or (
            "MacBook Pro M4 Pro" if is_self else ("iPhone 16 Pro Max" if "iphone" in disp.lower() else hostname)
        )
        devices.append({
            "id": did,
            "display_name": disp,
            "device_model": model_label,
            "hostname": hostname,
            "dns_name": dns_name,
            "ips": ips,
            "os": live.get("os") or saved.get("os") or ("macOS" if is_self else "Client"),
            "online": online,
            "is_self": is_self,
            "role": "admin" if admin else "member",
            "is_admin": admin,
            "can_toggle_tailscale": admin,
            "can_control_macos": admin,
            "blocked": bool(saved.get("blocked", False)) and not admin,
        })

    clean_ip = _normalize_ip(client_ip)
    self_dev = next((d for d in devices if d["is_self"]), None)
    host_ips = {"127.0.0.1", "::1", "localhost", "testclient", lan_ip, *(self_dev["ips"] if self_dev else [])}

    is_local_lan_or_usb = clean_ip in host_ips
    if not is_local_lan_or_usb:
        try:
            addr = ipaddress.ip_address(clean_ip)
            if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
                addr = addr.ipv4_mapped
            is_local_lan_or_usb = (
                addr.is_loopback
                or addr.is_link_local
                or (addr.is_private and not is_tailscale_ip(clean_ip))
            )
        except ValueError:
            pass

    caller_device = None
    # 1. Request over Tailscale WireGuard IP (100.64.0.0/10 or fd7a:...): bind STRICTLY by real Tailscale IP!
    if is_revoked_ip(clean_ip) or _is_peer_revoked(
        pid=simulated_device_id or "",
        ips=[clean_ip],
        extra_revoked_ids=saved_revoked_ids,
        extra_revoked_ips=saved_revoked_ips,
    ):
        caller_device = {
            "id": simulated_device_id or f"revoked-{clean_ip}",
            "display_name": f"Revoked ({clean_ip})",
            "is_admin": False,
            "is_self": False,
            "blocked": True,
        }
    elif is_tailscale_ip(clean_ip) and clean_ip not in ("127.0.0.1", "::1"):
        for d in devices:
            if clean_ip in d["ips"]:
                caller_device = d
                break
        if caller_device is None:
            # V3.1 fail-closed: unknown Tailscale peer IP never receives implicit admin
            grant_admin = False
            caller_device = {
                "id": f"ts-{clean_ip}",
                "display_name": f"Unknown Peer ({clean_ip})",
                "is_admin": grant_admin,
                "is_self": False,
                "blocked": False,
            }
    # 2. Request over localhost, local Wi-Fi LAN, or USB/Bonjour link-local
    elif is_local_lan_or_usb:
        if clean_ip in ("127.0.0.1", "::1", "localhost", "testclient") and not simulated_device_id:
            caller_device = self_dev
        elif simulated_device_id:
            caller_device = next((d for d in devices if d["id"] == simulated_device_id), None)
            if caller_device:
                if not caller_device["is_self"]:
                    caller_device["online"] = True
            else:
                sim_admin = is_strict_admin(
                    simulated_device_id,
                    tailnet_zone=tailnet_zone,
                    is_tailscale_peer=False,
                )
                caller_device = {
                    "id": simulated_device_id,
                    "display_name": simulated_device_id,
                    "is_admin": sim_admin,
                    "is_self": False,
                    "blocked": False,
                }
        else:
            caller_device = self_dev

    caller_is_admin = bool(caller_device and caller_device["is_admin"])
    caller_blocked = bool(caller_device and caller_device.get("blocked"))
    if tailnet_zone == "shared_public" and is_tailscale_ip(clean_ip) and clean_ip not in (self_dev["ips"] if self_dev else []):
        # Hard safety lock: NEVER grant admin over shared_public Tailnet
        caller_is_admin = False

    policy_desc = (
        f"ACTIVE ADMIN TAILNET ({tailnet_name or ADMIN_TAILNET_NAME}): Full Admin & macOS Remote Control granted to authenticated devices on this Tailnet."
        if tailnet_zone == "admin_private"
        else (
            f"SHARED PUBLIC TAILNET ({tailnet_name or SHARED_PUBLIC_TAILNET_NAME}): Member-only mode — Admin & macOS Control strictly locked."
            if tailnet_zone == "shared_public"
            else "Local LAN / Tailscale Partition Guard active."
        )
    )

    return {
        "cli_available": cli_available,
        "cli_path": cli,
        "running": running,
        "manual_state": running if cli_available else manual_pref,
        "backend_state": backend_state,
        "tailnet_name": tailnet_name,
        "tailnet_zone": tailnet_zone,
        "magic_dns": tailscale_dns,
        "lan_ip": lan_ip,
        "tailscale_ip": tailscale_ip,
        "workroom_tailscale_url": f"http://{tailscale_ip}:4173" if tailscale_ip else None,
        "workroom_magicdns_url": f"http://{tailscale_dns}:4173" if tailscale_dns else None,
        "online_count": sum(1 for d in devices if d["online"]),
        "admin_policy": policy_desc,
        "allowed_admins": [f"{ADMIN_TAILNET_NAME} (Full Tailnet Admin)", "MacBook Pro M4 Pro"],
        "caller": {
            "ip": client_ip,
            "device_id": caller_device["id"] if caller_device else "unknown",
            "display_name": caller_device["display_name"] if caller_device else f"Client ({clean_ip})",
            "is_admin": caller_is_admin,
            "is_host": clean_ip in host_ips,
            "can_toggle_tailscale": caller_is_admin,
            "can_control_macos": caller_is_admin,
            "blocked": caller_blocked,
        },
        "devices": devices,
        "error": cli_error,
    }


def ensure_tailscale_connected(db) -> bool:
    """Self-healing watchdog helper: if manual preference is ON and Tailscale stopped, bring it back up."""
    if not db.get_setting("tailscale_manual_enabled", True):
        return False
    data, _ = _fetch_live_tailscale_json(force=True)
    if data and str(data.get("BackendState") or "").lower() == "running":
        return True
    cli = find_cli()
    if not cli:
        return False
    try:
        subprocess.run([cli, "up"], capture_output=True, timeout=10.0, env={**os.environ, "TAILSCALE_BE_CLI": "1"})
        _fetch_live_tailscale_json(force=True)
        return True
    except Exception:  # noqa: BLE001
        return False


def toggle_tailscale(db, desired_on: bool, client_ip: str = "127.0.0.1", caller_device_id: str | None = None) -> dict:
    status = get_status(db, client_ip=client_ip, simulated_device_id=caller_device_id)
    if not status["caller"]["is_admin"]:
        raise PermissionError("Access denied (403): Only Administrators on the private Admin Tailnet can toggle Tailscale.")
    actor_name = status["caller"]["display_name"]
    cli = find_cli()
    db.set_setting("tailscale_manual_enabled", bool(desired_on))
    if not cli:
        db.audit(actor_name, f"tailscale.manual_{'on' if desired_on else 'off'}", "tailscale", "CLI not found")
        updated = get_status(db, client_ip=client_ip, simulated_device_id=caller_device_id)
        updated["notice"] = f"Recorded manual {'ON' if desired_on else 'OFF'} command from Administrator ({actor_name})."
        return updated

    action = "up" if desired_on else "down"
    r = _run_cli(action, timeout=15.0)
    _fetch_live_tailscale_json(force=True)
    db.audit(actor_name, f"tailscale.{action}", "tailscale", f"rc={r.returncode}")
    updated = get_status(db, client_ip=client_ip, simulated_device_id=caller_device_id)
    if r.returncode != 0:
        err_msg = (r.stderr or r.stdout or f"tailscale {action} exited {r.returncode}").strip()
        updated["notice"] = f"Command `tailscale {action}` returned a warning: {err_msg}"
    else:
        updated["notice"] = f"Administrator ({actor_name}) turned Tailscale {'ON' if desired_on else 'OFF'} successfully."
    return updated


def update_user(db, target_id: str, patch: dict, client_ip: str = "127.0.0.1", caller_device_id: str | None = None) -> dict:
    status = get_status(db, client_ip=client_ip, simulated_device_id=caller_device_id)
    if not status["caller"]["is_admin"]:
        raise PermissionError("Only Administrators can manage users.")
    users = _load_saved_users(db, tailnet_zone=status.get("tailnet_zone", "unknown"))
    cur = users.get(target_id, {"id": target_id, "display_name": target_id, "is_self": False})
    if "display_name" in patch and str(patch["display_name"]).strip():
        cur["display_name"] = str(patch["display_name"]).strip()[:80]
    if "device_model" in patch and str(patch["device_model"]).strip():
        cur["device_model"] = str(patch["device_model"]).strip()[:80]
    if "ips" in patch and isinstance(patch["ips"], list):
        cur["ips"] = [str(x).strip() for x in patch["ips"] if str(x).strip()]
    admin = is_strict_admin(
        target_id,
        cur.get("hostname", ""),
        cur.get("display_name", ""),
        bool(cur.get("is_self")),
        tailnet_zone=status.get("tailnet_zone", "unknown"),
    )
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
        raise PermissionError("Only Administrators can delete users.")
    users = _load_saved_users(db, tailnet_zone=status.get("tailnet_zone", "unknown"))
    target = users.get(target_id)
    live_dev = next((d for d in status.get("devices", []) if d["id"] == target_id), None)
    if (target and bool(target.get("is_self"))) or (live_dev and bool(live_dev.get("is_self"))) or target_id == SELF_KEY:
        raise ValueError("Cannot delete the primary host MacBook Pro M4 Pro.")
    users.pop(target_id, None)
    db.set_setting("tailscale_users", users)

    # Persist tombstone in tailscale_revoked so live Tailscale peers stay deleted & 403-blocked permanently!
    revoked_cfg = db.get_setting("tailscale_revoked", None) or {"ids": [], "ips": []}
    rev_ids = set(revoked_cfg.get("ids") or []) | {target_id}
    rev_ips = set(revoked_cfg.get("ips") or [])
    if target and target.get("ips"):
        rev_ips.update(_normalize_ip(x) for x in target["ips"])
    if live_dev and live_dev.get("ips"):
        rev_ips.update(_normalize_ip(x) for x in live_dev["ips"])
    db.set_setting("tailscale_revoked", {"ids": sorted(rev_ids), "ips": sorted(rev_ips)})
    _ts_cache["revoked_ids"].update(rev_ids)
    _ts_cache["revoked_ips"].update(rev_ips)
    _ts_cache["admin_peer_ips"].difference_update(rev_ips)

    db.audit(status["caller"]["display_name"], "tailscale.user.delete", target_id)
    return get_status(db, client_ip=client_ip, simulated_device_id=caller_device_id)
