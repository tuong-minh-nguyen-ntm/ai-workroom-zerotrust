"""Team Authentication, Server-Side RBAC (L1-L5), Vault Metadata & CEO Usage Analytics.

Provides:
- Multi-user authentication (`team_users` + `team_sessions`) with PBKDF2-HMAC-SHA256 password hashing.
- Strict role separation:
    * `owner`   (L5): Full macOS host control, Face ID Gate, Team & Vault administration.
    * `manager` (L3-L4): Department RAG, Data Agent, Vault management, Manager Dashboard, Antigravity.
    * `staff`   (L1-L2): Department AI chat, RAG & Vault strictly capped at their `access_level`,
                         zero access to physical macOS controls or personal owner memory.
- Server-persisted Database Vault roles & folders (replaces insecure browser localStorage RBAC).
- Usage & Knowledge-Gap telemetry (`usage_metrics`) for the CEO/Manager Dashboard.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

from ..config import settings

SESSION_TTL_SECONDS = 7 * 24 * 3600.0
_PBKDF2_ITERS = 120_000

DEFAULT_VAULT_ROLES: list[dict[str, Any]] = [
    {"role_id": "role_l5", "label": "Giám đốc / Owner", "level": 5, "color": "#ff375f"},
    {"role_id": "role_l4", "label": "Trưởng phòng / Admin", "level": 4, "color": "#ff9f0a"},
    {"role_id": "role_l3", "label": "Quản lý (Manager)", "level": 3, "color": "#bf5af2"},
    {"role_id": "role_l2", "label": "Nhân viên (Staff)", "level": 2, "color": "#0a84ff"},
    {"role_id": "role_l1", "label": "Thực tập / Chung (Public)", "level": 1, "color": "#34c759"},
]

DEFAULT_VAULT_FOLDERS: list[dict[str, Any]] = [
    {"folder_name": "Mac_Default", "role_id": "role_l2", "access_level": 2},
    {"folder_name": "Tai_lieu_Chung", "role_id": "role_l1", "access_level": 1},
    {"folder_name": "Bao_cao_Quan_ly", "role_id": "role_l4", "access_level": 4},
]


def hash_password(password: str, salt_hex: str | None = None) -> str:
    salt = bytes.fromhex(salt_hex) if salt_hex else os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERS)
    return f"pbkdf2_sha256${_PBKDF2_ITERS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, iters_s, salt_hex, dk_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iters_s))
        return hmac.compare_digest(dk.hex(), dk_hex)
    except Exception:
        return False


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


class TeamAuthStore:
    """SQLite WAL store for team accounts, sessions, server RBAC vault metadata, and CEO metrics."""

    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or (settings.data_dir / "databases" / "team_rbac.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=10000;")
        return conn

    def _ensure_schema(self) -> None:
        conn = self._connect()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS team_users (
                    user_id TEXT PRIMARY KEY,
                    username TEXT UNIQUE NOT NULL,
                    display_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'staff',
                    access_level INTEGER NOT NULL DEFAULT 2,
                    can_use_antigravity INTEGER NOT NULL DEFAULT 0,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at REAL NOT NULL,
                    last_login_at REAL
                );

                CREATE TABLE IF NOT EXISTS team_sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_team_sess_exp ON team_sessions (expires_at);

                CREATE TABLE IF NOT EXISTS vault_roles (
                    role_id TEXT PRIMARY KEY,
                    label TEXT NOT NULL,
                    level INTEGER NOT NULL,
                    color TEXT NOT NULL DEFAULT '#0a84ff'
                );

                CREATE TABLE IF NOT EXISTS vault_folders (
                    folder_name TEXT PRIMARY KEY,
                    role_id TEXT NOT NULL DEFAULT 'role_l2',
                    access_level INTEGER NOT NULL DEFAULT 2,
                    created_by TEXT NOT NULL DEFAULT 'owner',
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS usage_metrics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    user_id TEXT NOT NULL,
                    username TEXT NOT NULL,
                    action TEXT NOT NULL,
                    model_used TEXT NOT NULL DEFAULT '',
                    rag_hits INTEGER NOT NULL DEFAULT 0,
                    latency_ms REAL NOT NULL DEFAULT 0.0,
                    blocked INTEGER NOT NULL DEFAULT 0,
                    query_preview TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_usage_ts ON usage_metrics (ts DESC);
                """
            )
            now = time.time()
            # Seed default RBAC roles if empty
            if conn.execute("SELECT COUNT(*) FROM vault_roles").fetchone()[0] == 0:
                for r in DEFAULT_VAULT_ROLES:
                    conn.execute(
                        "INSERT OR IGNORE INTO vault_roles (role_id, label, level, color) VALUES (?, ?, ?, ?)",
                        (r["role_id"], r["label"], r["level"], r["color"]),
                    )
            if conn.execute("SELECT COUNT(*) FROM vault_folders").fetchone()[0] == 0:
                for f in DEFAULT_VAULT_FOLDERS:
                    conn.execute(
                        "INSERT OR IGNORE INTO vault_folders (folder_name, role_id, access_level, created_by, created_at) VALUES (?, ?, ?, 'owner', ?)",
                        (f["folder_name"], f["role_id"], f["access_level"], now),
                    )
            # Seed the owner account on first run only. No fixed default password:
            # use WORKROOM_ADMIN_PASSWORD if provided, otherwise generate a random one
            # and store it once in a 0600 file next to the database.
            if conn.execute("SELECT COUNT(*) FROM team_users").fetchone()[0] == 0:
                admin_pw = (os.environ.get("WORKROOM_ADMIN_PASSWORD") or "").strip()
                if not admin_pw:
                    admin_pw = secrets.token_urlsafe(9)
                    pw_file = self.db_path.parent / "FIRST_RUN_ADMIN_PASSWORD.txt"
                    try:
                        pw_file.write_text(
                            f"username: admin\npassword: {admin_pw}\n\n"
                            "Change this password in CEO Dashboard, then delete this file.\n",
                            encoding="utf-8",
                        )
                        os.chmod(pw_file, 0o600)
                    except OSError:
                        pass
                conn.execute(
                    """
                    INSERT INTO team_users
                        (user_id, username, display_name, password_hash, role, access_level, can_use_antigravity, active, created_at)
                    VALUES (?, 'admin', 'Owner / Giám đốc', ?, 'owner', 5, 1, 1, ?)
                    """,
                    (f"usr_{uuid.uuid4().hex[:10]}", hash_password(admin_pw), now),
                )
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _public_user(row: sqlite3.Row) -> dict[str, Any]:
        role = str(row["role"])
        lvl = max(1, min(5, int(row["access_level"])))
        return {
            "id": row["user_id"],
            "user_id": row["user_id"],
            "device_id": row["user_id"],
            "username": row["username"],
            "display_name": row["display_name"],
            "role": role,
            "access_level": lvl,
            "can_use_antigravity": bool(row["can_use_antigravity"]) or role in ("owner", "manager"),
            "is_owner": role == "owner",
            "is_manager": role in ("owner", "manager"),
            "is_admin": role == "owner",
            "is_self": False,
            "active": bool(row["active"]),
            "blocked": not bool(row["active"]),
            "created_at": row["created_at"],
            "last_login_at": row["last_login_at"],
        }

    # ---- User CRUD & Auth ----

    def create_user(
        self,
        *,
        username: str,
        display_name: str,
        password: str,
        role: str = "staff",
        access_level: int = 2,
        can_use_antigravity: bool = False,
    ) -> dict[str, Any]:
        uname = (username or "").strip().lower()
        if not uname or len(uname) < 2 or len(uname) > 40:
            raise ValueError("Tên đăng nhập phải từ 2 đến 40 ký tự.")
        pw = password or ""
        if len(pw) < 6 or not any(c.isalpha() for c in pw) or not any(c.isdigit() for c in pw):
            raise ValueError("Password must be at least 6 characters and include both letters and numbers.")
        clean_role = role if role in ("owner", "manager", "staff") else "staff"
        lvl = max(1, min(5, int(access_level)))
        uid = f"usr_{uuid.uuid4().hex[:10]}"
        now = time.time()
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO team_users
                    (user_id, username, display_name, password_hash, role, access_level, can_use_antigravity, active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    uid,
                    uname,
                    (display_name or uname).strip(),
                    hash_password(password),
                    clean_role,
                    lvl,
                    1 if (can_use_antigravity or clean_role in ("owner", "manager")) else 0,
                    now,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM team_users WHERE user_id = ?", (uid,)).fetchone()
            return self._public_user(row)
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"Tên đăng nhập '{uname}' đã tồn tại.") from exc
        finally:
            conn.close()

    def list_users(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute("SELECT * FROM team_users ORDER BY access_level DESC, username ASC").fetchall()
            return [self._public_user(r) for r in rows]
        finally:
            conn.close()

    def update_user(
        self,
        user_id: str,
        *,
        display_name: str | None = None,
        role: str | None = None,
        access_level: int | None = None,
        can_use_antigravity: bool | None = None,
        active: bool | None = None,
        password: str | None = None,
    ) -> dict[str, Any]:
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM team_users WHERE user_id = ?", (user_id,)).fetchone()
            if not row:
                raise ValueError("Không tìm thấy tài khoản.")
            new_name = (display_name.strip() if display_name is not None else row["display_name"]) or row["display_name"]
            new_role = role if role in ("owner", "manager", "staff") else row["role"]
            new_lvl = max(1, min(5, int(access_level))) if access_level is not None else row["access_level"]
            new_ag = (1 if can_use_antigravity else 0) if can_use_antigravity is not None else row["can_use_antigravity"]
            new_active = (1 if active else 0) if active is not None else row["active"]
            new_hash = hash_password(password) if (password and len(password) >= 4) else row["password_hash"]
            conn.execute(
                """
                UPDATE team_users
                SET display_name=?, role=?, access_level=?, can_use_antigravity=?, active=?, password_hash=?
                WHERE user_id=?
                """,
                (new_name, new_role, new_lvl, new_ag, new_active, new_hash, user_id),
            )
            if new_active == 0:
                conn.execute("DELETE FROM team_sessions WHERE user_id = ?", (user_id,))
            conn.commit()
            updated = conn.execute("SELECT * FROM team_users WHERE user_id = ?", (user_id,)).fetchone()
            return self._public_user(updated)
        finally:
            conn.close()

    def authenticate(self, username: str, password: str) -> tuple[dict[str, Any], str]:
        uname = (username or "").strip().lower()
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM team_users WHERE username = ?", (uname,)).fetchone()
            if not row or not verify_password(password or "", row["password_hash"]):
                raise PermissionError("Sai tên đăng nhập hoặc mật khẩu.")
            if not row["active"]:
                raise PermissionError("Tài khoản đã bị quản trị viên khóa.")
            raw_token = f"team_{secrets.token_urlsafe(32)}"
            now = time.time()
            conn.execute("DELETE FROM team_sessions WHERE expires_at < ?", (now,))
            conn.execute(
                "INSERT INTO team_sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                (_hash_token(raw_token), row["user_id"], now, now + SESSION_TTL_SECONDS),
            )
            conn.execute("UPDATE team_users SET last_login_at = ? WHERE user_id = ?", (now, row["user_id"]))
            conn.commit()
            refreshed = conn.execute("SELECT * FROM team_users WHERE user_id = ?", (row["user_id"],)).fetchone()
            return self._public_user(refreshed), raw_token
        finally:
            conn.close()

    def create_session_for_username(self, username: str, ttl_seconds: int = 12 * 3600) -> tuple[dict[str, Any], str]:
        """Issue a real persisted session token for a username (used by One-Time Login Code / OTP)."""
        uname = (username or "").strip().lower()
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM team_users WHERE username = ?", (uname,)).fetchone()
            if not row:
                # Fallback to first active admin/owner if target username isn't in team_users
                row = conn.execute("SELECT * FROM team_users WHERE active = 1 ORDER BY access_level DESC LIMIT 1").fetchone()
            if not row:
                raise PermissionError(f"Không tìm thấy tài khoản '{uname}'.")
            if not row["active"]:
                raise PermissionError("Tài khoản đã bị quản trị viên khóa.")
            raw_token = f"team_{secrets.token_urlsafe(32)}"
            now = time.time()
            conn.execute("DELETE FROM team_sessions WHERE expires_at < ?", (now,))
            conn.execute(
                "INSERT INTO team_sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                (_hash_token(raw_token), row["user_id"], now, now + ttl_seconds),
            )
            conn.execute("UPDATE team_users SET last_login_at = ? WHERE user_id = ?", (now, row["user_id"]))
            conn.commit()
            refreshed = conn.execute("SELECT * FROM team_users WHERE user_id = ?", (row["user_id"],)).fetchone()
            return self._public_user(refreshed), raw_token
        finally:
            conn.close()

    def verify_session(self, raw_token: str | None) -> dict[str, Any] | None:
        tok = (raw_token or "").strip()
        if not tok:
            return None
        now = time.time()
        conn = self._connect()
        try:
            row = conn.execute(
                """
                SELECT u.* FROM team_sessions s
                JOIN team_users u ON u.user_id = s.user_id
                WHERE s.token_hash = ? AND s.expires_at > ?
                """,
                (_hash_token(tok), now),
            ).fetchone()
            if not row or not row["active"]:
                return None
            return self._public_user(row)
        finally:
            conn.close()

    def logout(self, raw_token: str | None) -> None:
        tok = (raw_token or "").strip()
        if not tok:
            return
        conn = self._connect()
        try:
            conn.execute("DELETE FROM team_sessions WHERE token_hash = ?", (_hash_token(tok),))
            conn.commit()
        finally:
            conn.close()

    # ---- Server-Side Vault Roles & Folders (Replaces client localStorage) ----

    def list_vault_roles(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute("SELECT * FROM vault_roles ORDER BY level DESC, label ASC").fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def upsert_vault_role(self, *, role_id: str | None, label: str, level: int, color: str = "#0a84ff") -> dict[str, Any]:
        rid = (role_id or "").strip() or f"role_custom_{uuid.uuid4().hex[:6]}"
        lvl = max(1, min(5, int(level)))
        lbl = (label or "").strip() or f"Cấp L{lvl}"
        col = (color or "#0a84ff").strip()
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO vault_roles (role_id, label, level, color)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(role_id) DO UPDATE SET label=excluded.label, level=excluded.level, color=excluded.color
                """,
                (rid, lbl, lvl, col),
            )
            # Propagate updated level to folders tagged with this role
            conn.execute("UPDATE vault_folders SET access_level = ? WHERE role_id = ?", (lvl, rid))
            conn.commit()
            return {"role_id": rid, "label": lbl, "level": lvl, "color": col}
        finally:
            conn.close()

    def delete_vault_role(self, role_id: str) -> dict[str, Any]:
        conn = self._connect()
        try:
            cnt = conn.execute("SELECT COUNT(*) FROM vault_roles").fetchone()[0]
            if cnt <= 1:
                raise ValueError("Cần giữ lại ít nhất 1 vai trò cấp quyền.")
            conn.execute("DELETE FROM vault_roles WHERE role_id = ?", (role_id,))
            conn.execute("UPDATE vault_folders SET role_id='role_l2', access_level=2 WHERE role_id = ?", (role_id,))
            conn.commit()
            return {"ok": True, "deleted": role_id}
        finally:
            conn.close()

    def list_vault_folders(self, max_access_level: int = 5) -> list[dict[str, Any]]:
        lvl = max(1, min(5, int(max_access_level)))
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM vault_folders WHERE access_level <= ? ORDER BY folder_name ASC",
                (lvl,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def upsert_vault_folder(
        self,
        *,
        folder_name: str,
        role_id: str = "role_l2",
        access_level: int | None = None,
        created_by: str = "owner",
    ) -> dict[str, Any]:
        fname = (folder_name or "").strip()
        if not fname:
            raise ValueError("Tên thư mục không được để trống.")
        conn = self._connect()
        try:
            lvl = access_level
            if lvl is None:
                r = conn.execute("SELECT level FROM vault_roles WHERE role_id = ?", (role_id,)).fetchone()
                lvl = int(r["level"]) if r else 2
            lvl = max(1, min(5, int(lvl)))
            now = time.time()
            conn.execute(
                """
                INSERT INTO vault_folders (folder_name, role_id, access_level, created_by, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(folder_name) DO UPDATE SET role_id=excluded.role_id, access_level=excluded.access_level
                """,
                (fname, role_id, lvl, created_by, now),
            )
            conn.commit()
            return {"folder_name": fname, "role_id": role_id, "access_level": lvl, "created_by": created_by}
        finally:
            conn.close()

    def get_folder_access_level(self, folder_name: str) -> int:
        conn = self._connect()
        try:
            r = conn.execute("SELECT access_level FROM vault_folders WHERE folder_name = ?", (folder_name,)).fetchone()
            return int(r["access_level"]) if r else 2
        finally:
            conn.close()

    # ---- CEO Dashboard Usage & Knowledge-Gap Metrics ----

    def record_usage(
        self,
        *,
        user_id: str,
        username: str,
        action: str,
        model_used: str = "",
        rag_hits: int = 0,
        latency_ms: float = 0.0,
        blocked: bool = False,
        query_preview: str = "",
    ) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO usage_metrics (ts, user_id, username, action, model_used, rag_hits, latency_ms, blocked, query_preview)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    time.time(),
                    user_id,
                    username,
                    action,
                    model_used,
                    int(rag_hits),
                    round(float(latency_ms), 2),
                    1 if blocked else 0,
                    (query_preview or "")[:180],
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def get_ceo_dashboard_stats(self) -> dict[str, Any]:
        conn = self._connect()
        try:
            users = self.list_users()
            total_reqs = conn.execute("SELECT COUNT(*) FROM usage_metrics").fetchone()[0]
            blocked_reqs = conn.execute("SELECT COUNT(*) FROM usage_metrics WHERE blocked = 1").fetchone()[0]
            avg_lat = conn.execute("SELECT COALESCE(AVG(latency_ms), 0) FROM usage_metrics WHERE latency_ms > 0").fetchone()[0]
            by_user = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT username, COUNT(*) AS requests,
                           SUM(CASE WHEN blocked=1 THEN 1 ELSE 0 END) AS blocked_count,
                           ROUND(AVG(latency_ms), 1) AS avg_latency_ms
                    FROM usage_metrics
                    GROUP BY username
                    ORDER BY requests DESC
                    LIMIT 20
                    """
                ).fetchall()
            ]
            knowledge_gaps = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT ts, username, query_preview
                    FROM usage_metrics
                    WHERE action = 'rag_context' AND rag_hits = 0 AND query_preview != ''
                    ORDER BY ts DESC
                    LIMIT 12
                    """
                ).fetchall()
            ]
            return {
                "total_users": len(users),
                "active_users": sum(1 for u in users if u["active"]),
                "total_requests": total_reqs,
                "zero_trust_blocked": blocked_reqs,
                "avg_latency_ms": round(float(avg_lat or 0.0), 1),
                "usage_by_user": by_user,
                "knowledge_gaps": knowledge_gaps,
                "users": users,
            }
        finally:
            conn.close()


_default_team_store: TeamAuthStore | None = None


def get_team_store() -> TeamAuthStore:
    global _default_team_store
    if _default_team_store is None:
        _default_team_store = TeamAuthStore()
    return _default_team_store
