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


@router.post("/team/login")
async def team_login(body: TeamLoginReq, response: Response):
    store = team_auth.get_team_store()
    try:
        user, token = store.authenticate(body.username, body.password)
    except PermissionError as e:
        raise HTTPException(401, str(e))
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
_CEO_PW_MAP: dict[str, str] = {"admin": "workroom2026"}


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


@router.post("/team/otp/generate")
async def team_otp_generate(request: Request, body: TeamOtpGenReq):
    caller = _current_caller(request)
    if not (caller.get("is_owner") or caller.get("is_admin")):
        raise HTTPException(403, "Only Admin/Owner can generate one-time login codes.")
    raw = secrets.token_hex(3).upper()
    code = f"WR-{raw}"
    expires_at = time.time() + (body.ttl_minutes * 60)
    _OTP_CODES[code] = {
        "username": body.username.strip() or "admin",
        "expires_at": expires_at,
        "created_by": caller.get("username") or "owner",
        "used": False,
    }
    return {"ok": True, "code": code, "username": _OTP_CODES[code]["username"], "expires_at": expires_at, "ttl_minutes": body.ttl_minutes}


@router.get("/team/otp/list")
async def team_otp_list(request: Request):
    caller = _current_caller(request)
    if not (caller.get("is_owner") or caller.get("is_admin")):
        raise HTTPException(403, "Only Admin/Owner can view active codes.")
    now = time.time()
    active = [
        {"code": c, "username": v["username"], "expires_at": v["expires_at"], "used": v["used"]}
        for c, v in _OTP_CODES.items()
        if not v["used"] and v["expires_at"] > now
    ]
    return {"ok": True, "codes": active}


@router.post("/team/otp/login")
async def team_otp_login(body: TeamOtpLoginReq, response: Response):
    code = body.code.strip().upper()
    entry = _OTP_CODES.get(code)
    if not entry or entry.get("used") or entry.get("expires_at", 0) <= time.time():
        raise HTTPException(401, "Invalid, expired, or already used one-time code.")
    entry["used"] = True  # strictly single-use
    _OTP_CODES.pop(code, None)

    store = team_auth.get_team_store()
    # Create a real session token for the mapped user (or fallback to admin/owner)
    target_user = entry["username"]
    token = secrets.token_urlsafe(32)
    try:
        user = store.get_user_by_username(target_user) if hasattr(store, "get_user_by_username") else None
    except Exception:
        user = None
    if not user:
        user = {"user_id": f"otp_{target_user}", "username": target_user, "display_name": target_user, "role": "staff", "access_level": 2, "zone": "team_session"}
    # Register session in store if supported
    if hasattr(store, "create_session"):
        try:
            token = store.create_session(user.get("user_id") or target_user)
        except Exception:
            pass
    _mark_online(target_user)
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
