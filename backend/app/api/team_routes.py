"""FastAPI routes for Team Authentication, Server-Side RBAC Vault Metadata & CEO Dashboard."""
from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from ..core import auth_context, macos_controller, model_router, team_auth, workflow_engine

router = APIRouter(prefix="/api/v1", tags=["team-rbac-ceo"])


def _current_caller(request: Request) -> dict[str, Any]:
    caller = auth_context.current_device.get()
    if caller:
        return caller
    return dict(auth_context.LOCAL_DEVICE)


def _require_manager(request: Request) -> dict[str, Any]:
    caller = _current_caller(request)
    if not (caller.get("is_owner") or caller.get("is_manager") or caller.get("is_admin")):
        raise HTTPException(403, "Chỉ Quản lý hoặc Giám đốc (Owner/Manager) mới có quyền thực hiện thao tác này.")
    return caller


class TeamLoginReq(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class CreateTeamUserReq(BaseModel):
    username: str = Field(..., min_length=2, max_length=40)
    display_name: str = Field(..., min_length=1, max_length=80)
    password: str = Field(..., min_length=4, max_length=128)
    role: str = "staff"
    access_level: int = Field(default=2, ge=1, le=5)
    can_use_antigravity: bool = False


class UpdateTeamUserReq(BaseModel):
    display_name: str | None = None
    role: str | None = None
    access_level: int | None = Field(default=None, ge=1, le=5)
    can_use_antigravity: bool | None = None
    active: bool | None = None
    password: str | None = None


class VaultRoleReq(BaseModel):
    role_id: str | None = None
    label: str = Field(..., min_length=1, max_length=60)
    level: int = Field(..., ge=1, le=5)
    color: str = "#0a84ff"


class VaultFolderReq(BaseModel):
    folder_name: str = Field(..., min_length=1, max_length=80)
    role_id: str = "role_l2"
    access_level: int | None = Field(default=None, ge=1, le=5)


# ---- Brute-force protection: lock a (client, username) pair after repeated failures ----
_LOGIN_FAILS: dict[str, list[float]] = {}
_LOGIN_MAX_FAILS = 5
_LOGIN_WINDOW_S = 300.0
_LOGIN_LOCK_S = 300.0


def _login_key(request: Request, username: str) -> str:
    ip = (request.client.host if request.client else "unknown") or "unknown"
    return f"{ip}|{(username or '').strip().lower()}"


def _login_locked_for(key: str) -> int:
    """Seconds still locked (0 if the pair may try)."""
    import time as _t
    now = _t.time()
    stamps = [t for t in _LOGIN_FAILS.get(key, []) if now - t < _LOGIN_WINDOW_S]
    _LOGIN_FAILS[key] = stamps
    if len(stamps) >= _LOGIN_MAX_FAILS:
        return max(1, int(_LOGIN_LOCK_S - (now - stamps[-1])))
    return 0


@router.post("/team/login")
async def team_login(request: Request, body: TeamLoginReq, response: Response):
    store = team_auth.get_team_store()
    lock_key = _login_key(request, body.username)
    wait = _login_locked_for(lock_key)
    if wait:
        raise HTTPException(429, f"Quá nhiều lần đăng nhập sai. Vui lòng thử lại sau {wait} giây.")
    # 1. Check One-Time Username + Password first (single-use, revocable anytime by CEO)
    now = time.time()
    uname_in = body.username.strip().lower()
    pw_in = body.password.strip()
    matched_entry = None
    for entry in _OTP_CODES.values():
        if (
            not entry.get("revoked")
            and not entry.get("used")
            and entry.get("expires_at", 0) > now
            and entry.get("otp_username", "").lower() == uname_in
            and secrets.compare_digest(entry.get("otp_password", ""), pw_in)
        ):
            matched_entry = entry
            break

    if matched_entry is not None:
        _LOGIN_FAILS.pop(lock_key, None)
        matched_entry["used"] = True
        target_user = matched_entry["username"]
        try:
            user, token = store.create_session_for_username(target_user)
        except PermissionError as e:
            raise HTTPException(403, str(e))
        matched_entry["session_token"] = token
        matched_entry["active_session"] = True
        matched_entry["logged_in_at"] = now
        _mark_online(matched_entry["otp_username"])
        response.set_cookie(
            key="workroom_team_session",
            value=token,
            httponly=True,
            samesite="lax",
            path="/",  # Session-only cookie (not persistent)
        )
        return {
            "ok": True,
            "user": {**user, "display_name": f"{user.get('display_name') or target_user} (1x)", "zone": "team_session"},
            "token": token,
            "auth_method": "one_time_code",
        }

    # 2. Regular persistent username + password login
    try:
        user, token = store.authenticate(body.username, body.password)
    except PermissionError as e:
        import time as _t
        _LOGIN_FAILS.setdefault(lock_key, []).append(_t.time())
        raise HTTPException(401, str(e))
    _LOGIN_FAILS.pop(lock_key, None)
    _mark_online(user.get("username") or body.username)
    response.set_cookie(
        key="workroom_team_session",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=30 * 24 * 3600,  # Persistent 30-day session for regular username+password logins
        path="/",
    )
    return {"ok": True, "user": user, "token": token, "auth_method": "password"}


# ---- Online Presence & CEO-Only Credential Vault ----
_ONLINE_USERS: dict[str, float] = {}
_CEO_PW_MAP: dict[str, str] = {}  # filled only for accounts whose password was set through the CEO Dashboard


def _mark_online(username: str) -> None:
    if username:
        _ONLINE_USERS[username.lower()] = time.time()


def _is_online(username: str) -> bool:
    ts = _ONLINE_USERS.get((username or "").lower(), 0.0)
    return (time.time() - ts) < 900.0  # active within 15 minutes


# ---- One-Time Login Code (OTP) for Users ----
import secrets
import time

_OTP_CODES: dict[str, dict] = {}


class TeamOtpGenReq(BaseModel):
    username: str = "admin"
    ttl_minutes: int = Field(default=15, ge=1, le=120)


class TeamOtpLoginReq(BaseModel):
    code: str = Field(..., min_length=4, max_length=24)


class TeamOtpRevokeReq(BaseModel):
    code: str = Field(..., min_length=4, max_length=24)


@router.post("/team/otp/generate")
async def team_otp_generate(request: Request, body: TeamOtpGenReq):
    caller = _current_caller(request)
    if not (caller.get("is_owner") or caller.get("is_admin")):
        raise HTTPException(403, "Only Admin/Owner can generate one-time login codes.")
    raw = secrets.token_hex(3).upper()
    code = f"WR-{raw}"
    otp_username = f"otp-{secrets.token_hex(2)}"
    otp_password = secrets.token_urlsafe(6).replace("-", "A").replace("_", "9")[:8]
    expires_at = time.time() + (body.ttl_minutes * 60)
    target = body.username.strip() or "admin"
    _OTP_CODES[code] = {
        "code": code,
        "username": target,
        "otp_username": otp_username,
        "otp_password": otp_password,
        "expires_at": expires_at,
        "created_by": caller.get("username") or "owner",
        "used": False,
        "revoked": False,
        "active_session": False,
        "session_token": None,
    }
    return {
        "ok": True,
        "code": code,
        "username": target,
        "otp_username": otp_username,
        "otp_password": otp_password,
        "expires_at": expires_at,
        "ttl_minutes": body.ttl_minutes,
    }


@router.get("/team/otp/list")
async def team_otp_list(request: Request):
    caller = _current_caller(request)
    if not (caller.get("is_owner") or caller.get("is_admin")):
        raise HTTPException(403, "Only Admin/Owner can view active codes.")
    now = time.time()
    items = []
    for c, v in _OTP_CODES.items():
        is_live = bool(v.get("active_session")) and not v.get("revoked")
        is_expired = (not is_live) and (v.get("revoked") or v.get("used") or v.get("expires_at", 0) <= now)
        items.append({
            "code": c,
            "username": v["username"],
            "otp_username": v.get("otp_username", ""),
            "otp_password": v.get("otp_password", ""),
            "expires_at": v["expires_at"],
            "used": v["used"],
            "active_session": is_live,
            "expired": is_expired,
        })
    return {"ok": True, "codes": items}


@router.post("/team/otp/clear-old")
async def team_otp_clear_old(request: Request):
    caller = _current_caller(request)
    if not (caller.get("is_owner") or caller.get("is_admin")):
        raise HTTPException(403, "Only Admin/Owner can clear old one-time logins.")
    now = time.time()
    removed = 0
    for c in list(_OTP_CODES.keys()):
        v = _OTP_CODES[c]
        is_live = bool(v.get("active_session")) and not v.get("revoked")
        if (not is_live) and (v.get("revoked") or v.get("used") or v.get("expires_at", 0) <= now):
            _OTP_CODES.pop(c, None)
            removed += 1
    return {"ok": True, "removed": removed}


@router.post("/team/otp/revoke")
async def team_otp_revoke(request: Request, body: TeamOtpRevokeReq):
    caller = _current_caller(request)
    if not (caller.get("is_owner") or caller.get("is_admin")):
        raise HTTPException(403, "Only Admin/Owner can revoke one-time logins.")
    code = body.code.strip().upper()
    entry = _OTP_CODES.get(code)
    if not entry:
        raise HTTPException(404, "One-time code not found.")
    entry["revoked"] = True
    entry["active_session"] = False
    tok = entry.get("session_token")
    if tok:
        team_auth.get_team_store().logout(tok)
        entry["session_token"] = None
    _OTP_CODES.pop(code, None)
    return {"ok": True, "revoked": code}


@router.post("/team/otp/login")
async def team_otp_login(body: TeamOtpLoginReq, response: Response):
    code = body.code.strip().upper()
    entry = _OTP_CODES.get(code)
    if not entry or entry.get("revoked") or entry.get("used") or entry.get("expires_at", 0) <= time.time():
        raise HTTPException(401, "Invalid, expired, or already used one-time code.")
    entry["used"] = True  # strictly single-use

    store = team_auth.get_team_store()
    target_user = entry["username"]
    try:
        user, token = store.create_session_for_username(target_user)
    except PermissionError as exc:
        raise HTTPException(403, str(exc))
    entry["session_token"] = token
    entry["active_session"] = True
    entry["logged_in_at"] = time.time()
    _mark_online(entry.get("otp_username") or user.get("username") or target_user)
    response.set_cookie(
        key="workroom_team_session",
        value=token,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return {"ok": True, "user": {**user, "zone": "team_session"}, "token": token, "auth_method": "one_time_code"}


@router.post("/team/logout")
async def team_logout(request: Request, response: Response):
    tok = auth_context.team_token_from(request.headers)
    if tok:
        team_auth.get_team_store().logout(tok)
    response.delete_cookie("workroom_team_session", path="/")
    return {"ok": True}


@router.get("/team/me")
async def team_me(request: Request):
    caller = _current_caller(request)
    return {
        "authenticated": True,
        "user": {
            "user_id": caller.get("user_id") or caller.get("id", "__local__"),
            "username": caller.get("username") or "owner",
            "display_name": caller.get("display_name", "Owner"),
            "role": caller.get("role", "owner" if caller.get("is_admin") else "staff"),
            "access_level": int(caller.get("access_level", 5 if caller.get("is_admin") else 1)),
            "is_owner": bool(caller.get("is_owner", caller.get("is_self", False))),
            "is_manager": bool(caller.get("is_manager", caller.get("is_admin", False))),
            "can_use_antigravity": bool(caller.get("can_use_antigravity", caller.get("is_admin", False))),
            "zone": caller.get("zone", "loopback"),
        },
    }


@router.delete("/team/users/{user_id}")
async def team_delete_user(request: Request, user_id: str):
    caller = _require_manager(request)
    if not caller.get("is_owner") and caller.get("role") not in ("owner", "manager"):
        raise HTTPException(403, "Only CEO/Owner can delete accounts.")
    store = team_auth.get_team_store()
    target = next((u for u in store.list_users() if str(u.get("user_id")) == str(user_id)), None)
    if not target:
        raise HTTPException(404, "User not found.")
    if target.get("role") == "owner":
        raise HTTPException(400, "Cannot delete the Owner/CEO account.")
    if target.get("active"):
        raise HTTPException(400, "Lock the account before deleting it.")
    conn = store._connect()
    try:
        conn.execute("DELETE FROM team_users WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM team_sessions WHERE user_id = ?", (user_id,))
        conn.commit()
    finally:
        conn.close()
    _CEO_PW_MAP.pop(str(target.get("username") or "").lower(), None)
    _ONLINE_USERS.pop(str(target.get("username") or "").lower(), None)
    return {"ok": True, "deleted": user_id}


@router.get("/team/users")
async def team_list_users(request: Request):
    _require_manager(request)
    return {"users": team_auth.get_team_store().list_users()}


@router.post("/team/users", status_code=201)
async def team_create_user(request: Request, body: CreateTeamUserReq):
    caller = _require_manager(request)
    if body.role == "owner" and not caller.get("is_owner"):
        raise HTTPException(403, "Chỉ Owner mới được tạo tài khoản Owner.")
    try:
        user = team_auth.get_team_store().create_user(
            username=body.username,
            display_name=body.display_name,
            password=body.password,
            role=body.role,
            access_level=body.access_level,
            can_use_antigravity=body.can_use_antigravity,
        )
        _CEO_PW_MAP[body.username.strip().lower()] = body.password
        return {"ok": True, "user": user}
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.patch("/team/users/{user_id}")
async def team_update_user(request: Request, user_id: str, body: UpdateTeamUserReq):
    caller = _require_manager(request)
    if body.role == "owner" and not caller.get("is_owner"):
        raise HTTPException(403, "Chỉ Owner mới được gán quyền Owner.")
    try:
        user = team_auth.get_team_store().update_user(
            user_id,
            display_name=body.display_name,
            role=body.role,
            access_level=body.access_level,
            can_use_antigravity=body.can_use_antigravity,
            active=body.active,
            password=body.password,
        )
        return {"ok": True, "user": user}
    except ValueError as e:
        raise HTTPException(404, str(e))


@router.get("/team/dashboard")
async def team_ceo_dashboard(request: Request):
    """CEO & Department Manager Observability Dashboard."""
    caller = _require_manager(request)
    is_ceo = bool(caller.get("is_owner") or caller.get("role") == "owner")
    stats = team_auth.get_team_store().get_ceo_dashboard_stats()
    for u in stats.get("users") or []:
        uname = str(u.get("username") or "").lower()
        u["online"] = _is_online(uname)
        if is_ceo and uname in _CEO_PW_MAP:
            u["ceo_password"] = _CEO_PW_MAP[uname]
    stats["router"] = model_router.get_model_router().get_capacity_status()
    stats["workflow_jobs"] = workflow_engine.get_workflow_queue().list_jobs(limit=15)
    return stats


# ---- Server-Side Vault Roles & Folders API ----

@router.get("/vault/meta")
async def vault_get_meta(request: Request):
    caller = _current_caller(request)
    lvl = int(caller.get("access_level", 5 if caller.get("is_admin") else 1))
    store = team_auth.get_team_store()
    return {
        "caller_access_level": lvl,
        "can_manage": bool(caller.get("is_owner") or caller.get("is_manager") or caller.get("is_admin")),
        "roles": store.list_vault_roles(),
        "folders": store.list_vault_folders(max_access_level=lvl),
    }


@router.post("/vault/roles")
async def vault_upsert_role(request: Request, body: VaultRoleReq):
    _require_manager(request)
    role = team_auth.get_team_store().upsert_vault_role(
        role_id=body.role_id, label=body.label, level=body.level, color=body.color
    )
    return {"ok": True, "role": role}


@router.delete("/vault/roles/{role_id}")
async def vault_delete_role(request: Request, role_id: str):
    _require_manager(request)
    try:
        return team_auth.get_team_store().delete_vault_role(role_id)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/vault/folders")
async def vault_upsert_folder(request: Request, body: VaultFolderReq):
    caller = _require_manager(request)
    safe_name = re.sub(r"[^a-zA-Z0-9_\-\u00C0-\u1EF9 ]+", "", body.folder_name.strip()).strip()
    if not safe_name:
        raise HTTPException(400, "Tên thư mục không hợp lệ.")
    target_dir = (macos_controller._UPLOADS_DIR / safe_name).resolve()
    if not target_dir.is_relative_to(macos_controller._UPLOADS_DIR.resolve()):
        raise HTTPException(400, "Đường dẫn thư mục không hợp lệ.")
    target_dir.mkdir(parents=True, exist_ok=True)
    folder = team_auth.get_team_store().upsert_vault_folder(
        folder_name=safe_name,
        role_id=body.role_id,
        access_level=body.access_level,
        created_by=caller.get("username") or caller.get("display_name") or "owner",
    )
    return {"ok": True, "folder": folder}
