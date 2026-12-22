"""V3.1 Request Identity Context.

Policy (Confirmed by Owner):
1. Loopback (127.0.0.1 / ::1, no proxy headers): Local Mac host admin (`is_self=True`).
2. Paired Bearer Token (Authorization: Bearer or workroom_session cookie) over Tailscale OR Home Wi-Fi LAN:
   Authenticated Admin (`is_admin=True`). Raw LAN IP or `caller_device_id` WITHOUT a valid token is NEVER trusted as Admin.
3. Shared Multi-User Tailnet (`shared_public`):
   Unauthenticated peers may ONLY use non-admin chat paths (Gemini / AI Local) with `is_admin=False`.
"""
from __future__ import annotations

import ipaddress
import os
from contextvars import ContextVar

from . import device_auth, team_auth

current_device: ContextVar[dict | None] = ContextVar("workroom_current_device", default=None)

LOCAL_DEVICE = {
    "id": "__local__",
    "user_id": "__local__",
    "username": "owner",
    "device_id": "__local__",
    "display_name": "This Mac (Owner)",
    "role": "owner",
    "access_level": 5,
    "can_use_antigravity": True,
    "is_owner": True,
    "is_manager": True,
    "is_admin": True,
    "is_self": True,
    "blocked": False,
    "zone": "loopback",
}
_PROXY_HEADERS = ("x-forwarded-for", "x-real-ip", "forwarded", "tailscale-user-login", "tailscale-user-name")

# Reachable without a bearer token (pairing needs 8-digit code; login needs P-256 or username/password; health is harmless)
PUBLIC_PATHS = {
    "/api/health",
    "/api/v1/health",
    "/api/v1/security/pair",
    "/api/v1/security/session/challenge",
    "/api/v1/security/session",
    "/api/v1/team/login",
    "/api/v1/team/logout",
    "/api/v1/team/me",
}

# Safe productivity API prefixes allowed for authenticated Team Staff / Managers (NO physical macOS host control!)
TEAM_MEMBER_PREFIXES = (
    "/api/health",
    "/api/news",
    "/api/gemini/models",
    "/api/run",
    "/api/v1/health",
    "/api/v1/queue",
    "/api/v1/models",
    "/api/v1/chat/completions",
    "/api/v1/conversations",
    "/api/v1/team/",
    "/api/v1/vault/",
    "/api/v1/macos/uploads",
    "/api/v1/macos/upload-db",
    "/api/v1/orchestrator/rag/",
    "/api/v1/orchestrator/memory/",
    "/api/v1/orchestrator/extract-and-scan",
    "/api/v1/orchestrator/scan",
    "/api/v1/orchestrator/sql/",
    "/api/v1/orchestrator/antigravity/",
    "/api/v1/orchestrator/export",
    "/api/v1/orchestrator/conversations",
    "/api/v1/orchestrator/router/status",
    "/api/v1/orchestrator/chat-stream",
)

# Non-admin member chat paths preserved for shared multi-user Tailnet (`shared_public`)
SHARED_MEMBER_PATHS = {
    "/api/gemini/models",
    "/api/run",
    "/api/run/stream",
    "/api/v1/queue",
    "/api/v1/tailscale/status",
    "/api/v1/models",
    "/api/v1/models/status",
    "/api/v1/chat/completions",
}

_TAILNET_V4 = ipaddress.ip_network("100.64.0.0/10")
_TAILNET_V6 = ipaddress.ip_network("fd7a:115c:a1e0::/48")


def testing_enabled() -> bool:
    return os.environ.get("WORKROOM_TESTING") == "1"


def normalize_ip(ip: str) -> str:
    ip = (ip or "").split("%")[0].strip()
    return ip[7:] if ip.lower().startswith("::ffff:") else ip


def is_loopback(ip: str) -> bool:
    ip = normalize_ip(ip)
    if testing_enabled() and ip == "testclient":
        return True
    try:
        return ipaddress.ip_address(ip).is_loopback
    except ValueError:
        return False


def is_tailnet_ip(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(normalize_ip(ip))
    except ValueError:
        return False
    return a in (_TAILNET_V4 if a.version == 4 else _TAILNET_V6)


def is_private_lan_ip(ip: str) -> bool:
    norm = normalize_ip(ip)
    if is_loopback(norm) or is_tailnet_ip(norm):
        return False
    try:
        a = ipaddress.ip_address(norm)
        return a.is_private or a.is_link_local
    except ValueError:
        return False


def bearer_from(headers) -> str | None:
    h = headers.get("authorization") or ""
    if h.lower().startswith("bearer "):
        return h[7:].strip()
    for part in (headers.get("cookie") or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == "workroom_session" and v:
            return v
    return None


def team_token_from(headers) -> str | None:
    xt = (headers.get("x-team-token") or "").strip()
    if xt:
        return xt
    h = headers.get("authorization") or ""
    if h.lower().startswith("bearer team_"):
        return h[7:].strip()
    for part in (headers.get("cookie") or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == "workroom_team_session" and v:
            return v
    return None


def path_allowed_for_team_member(path: str) -> bool:
    if path in PUBLIC_PATHS or path in SHARED_MEMBER_PATHS:
        return True
    return any(path == p or path.startswith(p) for p in TEAM_MEMBER_PREFIXES)


def resolve_caller(db, *, client_ip: str, headers, tailnet_zone: str = "admin_private") -> dict | None:
    """Return authenticated caller (`owner`, `manager`, `staff`), shared member, or None."""
    # 1. Explicit Team User Session (cookie or X-Team-Token) takes priority even on localhost
    #    so Staff/Manager RBAC works identically on local & LAN/Tailscale browsers.
    team_tok = team_token_from(headers)
    if team_tok:
        u = team_auth.get_team_store().verify_session(team_tok)
        if u:
            u["zone"] = "team_session"
            return u

    proxied = any(h in headers for h in _PROXY_HEADERS)
    if is_loopback(client_ip) and not proxied:
        return dict(LOCAL_DEVICE)

    allowed_net = is_loopback(client_ip) or is_tailnet_ip(client_ip) or is_private_lan_ip(client_ip)
    if not allowed_net:
        return None

    # Shared Tailnet (`shared_public`) NEVER gets Admin even with a token!
    if is_tailnet_ip(client_ip) and tailnet_zone == "shared_public":
        return {
            "id": f"shared-{normalize_ip(client_ip)}",
            "user_id": f"shared-{normalize_ip(client_ip)}",
            "username": f"shared-{normalize_ip(client_ip)}",
            "device_id": f"shared-{normalize_ip(client_ip)}",
            "display_name": f"Shared Member ({normalize_ip(client_ip)})",
            "role": "staff",
            "access_level": 1,
            "can_use_antigravity": False,
            "is_owner": False,
            "is_manager": False,
            "is_admin": False,
            "is_self": False,
            "blocked": False,
            "zone": "shared_public",
        }

    # Both Admin Tailnet AND Home Wi-Fi LAN require a valid paired Bearer Token — never raw IP or caller_device_id!
    dev = device_auth.verify_session_token(db, bearer_from(headers))
    if not dev:
        return None
    return {
        "id": dev["device_id"],
        "user_id": dev["device_id"],
        "username": "owner_device",
        "device_id": dev["device_id"],
        "display_name": dev["display_name"],
        "role": "owner",
        "access_level": 5,
        "can_use_antigravity": True,
        "is_owner": True,
        "is_manager": True,
        "is_admin": True,
        "is_self": False,
        "blocked": False,
        "zone": "tailnet" if is_tailnet_ip(client_ip) else "home_lan",
    }


def require_admin() -> dict:
    dev = current_device.get()
    if not dev or not dev.get("is_admin") or dev.get("blocked"):
        raise PermissionError("Access denied (403): a paired device with a valid session token is required.")
    return dev


def require_local() -> dict:
    dev = require_admin()
    if not dev.get("is_self"):
        raise PermissionError("This action can only be performed on the Mac itself.")
    return dev
