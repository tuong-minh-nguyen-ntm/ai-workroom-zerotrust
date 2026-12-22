"""Zero-Trust Risk Policy Engine & Face ID Antigravity Session Gate.

Security Model (Approved by Admin):
- GREEN: Safe read-only & standard macOS controls -> auto-execute + audit.
- YELLOW: Local non-destructive edits -> execute + audit.
- RED_ANTIGRAVITY: Antigravity Desktop macOS automation & build/test commands ->
  Requires iPhone 16 Pro Max Face ID ONCE to grant an active Antigravity macOS Session Pass
  (default 4h, revocable anytime in 1 tap). While active, Antigravity can operate directly
  on macOS without interrupting normal work.
- RED_CRITICAL: Destructive deletions, sudo/system changes, force-push/hard-reset,
  credential access, external send, shutdown/reboot -> ALWAYS pauses and requires a fresh
  one-time Face ID Challenge Nonce (90s TTL) on iPhone 16 Pro Max, NEVER bypassed by any pass.
"""
from __future__ import annotations

import hmac
import json
import re
import secrets
import time
import uuid

APPROVAL_TTL_SECONDS = 90.0
DEFAULT_PASS_TTL_SECONDS = 4 * 3600.0  # 4 hours, revocable anytime on iPhone
ANTIGRAVITY_PASS_SCOPE = "antigravity_macos"

RISK_SCHEMA = """
CREATE TABLE IF NOT EXISTS risk_approvals (
  id TEXT PRIMARY KEY,
  nonce TEXT NOT NULL,
  risk_level TEXT NOT NULL,
  action TEXT NOT NULL,
  title TEXT NOT NULL,
  summary TEXT NOT NULL,
  params_json TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT 'macos_control',
  grant_session_eligible INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'pending',
  result TEXT,
  created_by TEXT NOT NULL DEFAULT 'Local',
  created_at REAL NOT NULL,
  expires_at REAL NOT NULL,
  decided_at REAL,
  decided_by TEXT
);
CREATE INDEX IF NOT EXISTS idx_risk_approvals_status ON risk_approvals(status, created_at DESC);

CREATE TABLE IF NOT EXISTS faceid_sessions (
  scope TEXT PRIMARY KEY,
  active INTEGER NOT NULL DEFAULT 0,
  granted_by TEXT NOT NULL DEFAULT 'iPhone 16 Pro Max',
  granted_at REAL NOT NULL DEFAULT 0,
  expires_at REAL NOT NULL DEFAULT 0,
  revoked_at REAL
);
"""

# Patterns that ALWAYS trigger RED_CRITICAL even when Antigravity Face ID Session Pass is active.
_CRITICAL_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"(?:\brm\s+-[a-z]*[rf]|\brm\s+|\brmdir\b|\bunlink\b|\bshred\b|\bsrm\b|"
            r"empty\s+trash|dọn\s+thùng\s+rác|x[óo][áa]\s+(?:file|tệp|thư\s+mục|folder|toàn\s+bộ|tất\s+cả|sạch|dữ\s+liệu|hết|vĩnh\s+viễn|repo|dự\s+án|database|db)|"
            r"delete\s+(?:file|folder|directory|all|repo|project|database|data)|remove\s+(?:file|folder|directory|all)|\bwipe\b)",
            re.IGNORECASE,
        ),
        "Destructive file/data deletion detected",
    ),
    (
        re.compile(
            r"(?:\bsudo\b|\bsu\s+-|\bchmod\s+777\b|\bchown\b|\bdiskutil\b|\bmkfs\b|\bdd\s+if=|"
            r"\bshutdown\b|\breboot\b|\bhalt\b|\bkillall\b|\bpkill\s+-9\b|\bcsrutil\b|"
            r"launchctl\s+(?:unload|remove)|tắt\s+máy\s+tính|tắt\s+macbook|khởi\s+động\s+lại\s+mac|format\s+ổ)",
            re.IGNORECASE,
        ),
        "Privileged system or power command detected",
    ),
    (
        re.compile(
            r"(?:git\s+push\s+(?:--force|-f)\b|git\s+reset\s+--hard\b|git\s+clean\s+-[a-z]*f|"
            r"\bdrop\s+(?:table|database)\b|\btruncate\s+table\b)",
            re.IGNORECASE,
        ),
        "Irreversible Git or database destruction detected",
    ),
    (
        re.compile(
            r"(?:security\s+(?:find-generic-password|dump-keychain|delete-generic-password)|"
            r"\bid_rsa\b|\bid_ed25519\b|\.pem\b|\.p12\b|(^|\s|/)\.env(\s|$|\.)|export\s+keychain)",
            re.IGNORECASE,
        ),
        "Sensitive credential or Keychain access detected",
    ),
    (
        re.compile(
            r"(?:gửi\s+(?:email|mail|thư)\s+(?:cho|tới|đến)|send\s+email\s+to|"
            r"chuyển\s+tiền|thanh\s+toán|transfer\s+money|wire\s+transfer)",
            re.IGNORECASE,
        ),
        "External communication or financial action detected",
    ),
]

_CRITICAL_ACTIONS = {
    "delete_file",
    "delete_folder",
    "empty_trash",
    "shutdown_mac",
    "reboot_mac",
    "format_disk",
    "sudo_command",
    "edit_file",
    "send_file",
    "send_message",
}

_ANTIGRAVITY_ACTIONS = {
    "antigravity_gui",
    "antigravity_dispatch",
    "antigravity_bridge",
    "antigravity_action",
}

_BUILD_TEST_SHELL_RE = re.compile(
    r"^(?:python3?\s+-m\s+)?(pytest|xcodebuild|swift\s+build|swiftc|npm\s+(?:test|run\s+build)|ruff\s+check|cargo\s+(?:test|build))\b",
    re.IGNORECASE,
)

# Strictly safe read-only terminal diagnostics (NO chaining/redirection allowed!)
_SHELL_META_RE = re.compile(r"[;&|><`$()\n\r]")
_SAFE_READONLY_SHELL_RE = re.compile(
    r"^(?:ls|ll|pwd|whoami|id|date|uptime|uname|sw_vers|df|du|ps|pmset\s+-g|sysctl\s+hw\.|"
    r"ollama\s+(?:ps|list|--version)|git\s+(?:status|branch|log|diff|rev-parse|remote\s+-v)|"
    r"ifconfig|scutil\s+--get|memory_pressure|vm_stat|which)\b",
    re.IGNORECASE,
)

_YELLOW_ACTIONS = {
    "save_file",
    "close_file",
    "quit_app",
    "unload_all_models",
    "set_clipboard",
    "open_url",
}


class RiskApprovalRequired(Exception):
    """Raised when an action must pause for iPhone 16 Pro Max Face ID approval."""

    def __init__(self, approval: dict):
        self.approval = approval
        super().__init__(approval.get("title") or "Face ID approval required on iPhone 16 Pro Max.")


def ensure_tables(db) -> None:
    with db.connect() as c:
        c.executescript(RISK_SCHEMA)


def _expire_stale(db) -> None:
    now_ts = time.time()
    db.execute(
        "UPDATE risk_approvals SET status='expired', decided_at=? WHERE status='pending' AND expires_at <= ?",
        (now_ts, now_ts),
    )
    db.execute(
        "UPDATE faceid_sessions SET active=0 WHERE active=1 AND expires_at <= ?",
        (now_ts,),
    )


def _format_approval(row: dict) -> dict:
    now_ts = time.time()
    rem = max(0, int(round(float(row["expires_at"]) - now_ts)))
    try:
        params = json.loads(row["params_json"]) if row.get("params_json") else {}
    except Exception:  # noqa: BLE001
        params = {}
    return {
        "id": row["id"],
        "nonce": row["nonce"],
        "risk_level": row["risk_level"],
        "action": row["action"],
        "title": row["title"],
        "summary": row["summary"],
        "params": params,
        "params_sha256": params_sha256(params),
        "source": row["source"],
        "grant_session_eligible": bool(row["grant_session_eligible"]),
        "status": row["status"],
        "result": row.get("result"),
        "created_by": row["created_by"],
        "created_at": float(row["created_at"]),
        "expires_at": float(row["expires_at"]),
        "remaining_seconds": rem,
        "decided_by": row.get("decided_by"),
    }


def detect_critical_reason(text: str) -> str | None:
    if not text:
        return None
    for pat, reason in _CRITICAL_PATTERNS:
        if pat.search(text):
            return reason
    return None


def classify_action(action: str, params: dict | None = None, raw_text: str = "") -> tuple[str, str]:
    """Return (risk_level, reason): 'green' | 'yellow' | 'red_antigravity' | 'red_critical'."""
    act = (action or "").strip().lower()
    prm = params if isinstance(params, dict) else {}

    # Inspect all text payloads for destructive / critical intent first (highest precedence!)
    inspect_parts = [raw_text]
    for k in ("raw_prompt", "prompt", "command", "query", "path", "text", "message"):
        v = prm.get(k)
        if isinstance(v, str) and v.strip():
            inspect_parts.append(v.strip())
    combined = "\n".join(p for p in inspect_parts if p)
    if act == "ai_command" and "<untrusted_data" in combined:
        # Strip read-only Hybrid RAG reference blocks before critical-keyword matching
        # so summarizing security/research PDFs that mention "keychain" or "credential"
        # doesn't falsely trigger a Face ID gate.
        combined = re.sub(r"<untrusted_data\b[^>]*>[\s\S]*?</untrusted_data>", "", combined, flags=re.I)

    if act in _CRITICAL_ACTIONS:
        return "red_critical", f"Critical system action '{act}' requires Face ID confirmation"

    crit_reason = detect_critical_reason(combined)
    if crit_reason:
        return "red_critical", crit_reason

    if act in _ANTIGRAVITY_ACTIONS:
        return "red_antigravity", "Antigravity macOS operation requires Face ID authorization"

    if act == "run_shell":
        cmd = str(prm.get("command") or "").strip()
        has_meta = bool(_SHELL_META_RE.search(cmd))
        from . import shell_policy

        if shell_policy.parse_readonly(cmd) is not None:
            return "green", f"Safe read-only diagnostic shell command '{cmd[:60]}'"
        if not has_meta and _BUILD_TEST_SHELL_RE.search(cmd):
            return "red_antigravity", f"Build/test command '{cmd[:60]}' requires Face ID authorization"
        return "red_critical", f"Arbitrary Terminal shell command '{cmd[:60]}' requires one-time Face ID approval"

    if act in _YELLOW_ACTIONS:
        return "yellow", f"Local state-changing action '{act}'"

    return "green", f"Standard safe action '{act}'"


def get_antigravity_pass(db) -> dict:
    ensure_tables(db)
    _expire_stale(db)
    rows = db.query("SELECT * FROM faceid_sessions WHERE scope=?", (ANTIGRAVITY_PASS_SCOPE,))
    now_ts = time.time()
    if not rows:
        return {
            "scope": ANTIGRAVITY_PASS_SCOPE,
            "active": False,
            "granted_by": None,
            "remaining_seconds": 0,
            "expires_at": 0.0,
            "policy": "Face ID required once to authorize Antigravity macOS operations; delete & critical actions ALWAYS require Face ID.",
        }
    r = rows[0]
    active = bool(r["active"]) and float(r["expires_at"]) > now_ts
    rem = max(0, int(round(float(r["expires_at"]) - now_ts))) if active else 0
    return {
        "scope": ANTIGRAVITY_PASS_SCOPE,
        "active": active,
        "granted_by": r["granted_by"] if active else None,
        "remaining_seconds": rem,
        "expires_at": float(r["expires_at"]) if active else 0.0,
        "policy": "Antigravity authorized via Face ID. Delete & critical commands STILL require one-time Face ID.",
    }


def grant_antigravity_pass(
    db,
    granted_by: str = "iPhone 16 Pro Max",
    ttl_seconds: float = DEFAULT_PASS_TTL_SECONDS,
) -> dict:
    ensure_tables(db)
    now_ts = time.time()
    exp = now_ts + max(300.0, min(ttl_seconds, 12 * 3600.0))
    db.execute(
        "INSERT INTO faceid_sessions(scope, active, granted_by, granted_at, expires_at, revoked_at) "
        "VALUES (?, 1, ?, ?, ?, NULL) "
        "ON CONFLICT(scope) DO UPDATE SET active=1, granted_by=excluded.granted_by, "
        "granted_at=excluded.granted_at, expires_at=excluded.expires_at, revoked_at=NULL",
        (ANTIGRAVITY_PASS_SCOPE, granted_by, now_ts, exp),
    )
    db.audit(granted_by, "risk.grant_antigravity_pass", ANTIGRAVITY_PASS_SCOPE, f"ttl={int(ttl_seconds)}s")
    return get_antigravity_pass(db)


def revoke_antigravity_pass(db, actor: str = "iPhone 16 Pro Max") -> dict:
    ensure_tables(db)
    now_ts = time.time()
    db.execute(
        "UPDATE faceid_sessions SET active=0, revoked_at=? WHERE scope=?",
        (now_ts, ANTIGRAVITY_PASS_SCOPE),
    )
    db.audit(actor, "risk.revoke_antigravity_pass", ANTIGRAVITY_PASS_SCOPE, "revoked by admin")
    return get_antigravity_pass(db)


def create_pending_approval(
    db,
    *,
    risk_level: str,
    action: str,
    title: str,
    summary: str,
    params: dict,
    source: str = "macos_control",
    created_by: str = "Local",
    ttl_seconds: float = APPROVAL_TTL_SECONDS,
) -> dict:
    ensure_tables(db)
    _expire_stale(db)
    aid = str(uuid.uuid4())
    nonce = secrets.token_hex(16)
    now_ts = time.time()
    exp_ts = now_ts + ttl_seconds
    grant_eligible = 1 if risk_level == "red_antigravity" else 0
    db.execute(
        "INSERT INTO risk_approvals "
        "(id, nonce, risk_level, action, title, summary, params_json, source, grant_session_eligible, status, created_by, created_at, expires_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)",
        (
            aid,
            nonce,
            risk_level,
            action,
            title[:160],
            summary[:1200],
            json.dumps(params or {}, ensure_ascii=False),
            source,
            grant_eligible,
            created_by,
            now_ts,
            exp_ts,
        ),
    )
    db.audit(created_by, "risk.approval_requested", f"{risk_level}:{action}", title[:200])
    row = db.query("SELECT * FROM risk_approvals WHERE id=?", (aid,))[0]
    formatted = _format_approval(row)
    try:
        from . import companion_events, security_telemetry

        companion_events.publish("risk_approval", formatted)
        security_telemetry.record_pending_approval(formatted)
    except Exception:  # noqa: BLE001
        pass
    return formatted


_BENIGN_VERB_RE = re.compile(
    r"(tóm\s*tắt|summar|giải\s*thích|explain|review|đánh\s*giá|đọc|\bread\b|liệt\s*kê|\blist\b|hiển\s*thị|\bshow\b|tìm|\bfind\b|"
    r"search|check|kiểm\s*tra|analy[sz]e|phân\s*tích|describe|mô\s*tả|status|trạng\s*thái)",
    re.IGNORECASE,
)
_MUTATION_RE = re.compile(
    r"(xóa|xoá|delete|remove|\brm\b|dọn|clear|wipe|erase|trash|thùng\s*rác|overwrite|ghi\s*đè|làm\s*trống|reset|force|chmod|chown|"
    r"upload|tải\s*lên|lên\s*server|\bsend\b|email|push|publish|deploy|install|cài\s*đặt|sudo|curl|wget|token|secret|password|"
    r"mật\s*khẩu|\.env|ssh|key|\bmove\b|di\s*chuyển|rename|đổi\s*tên|format|drop|truncate)",
    re.IGNORECASE,
)


def is_benign_antigravity_prompt(text: str) -> bool:
    """Fail-closed: True only for clearly read/summarise/inspect prompts with zero mutation keywords."""
    inner = text.rsplit(":", 1)[-1] if ":" in text else text
    return bool(_BENIGN_VERB_RE.search(inner)) and not _MUTATION_RE.search(text)


def evaluate_gate(
    db,
    *,
    action: str,
    params: dict | None = None,
    raw_text: str = "",
    source: str = "macos_control",
    created_by: str = "Local",
) -> dict:
    """Evaluate Risk Gate for an action.
    Returns {'allowed': True, 'risk_level': ..., 'via_pass': bool} OR
    {'allowed': False, 'risk_level': ..., 'approval': <dict>}."""
    ensure_tables(db)
    _expire_stale(db)
    prm = params if isinstance(params, dict) else {}
    _t0 = time.perf_counter()
    tier, reason = classify_action(action, prm, raw_text=raw_text)
    _latency_ms = round((time.perf_counter() - _t0) * 1000.0, 3)

    if tier == "red_antigravity":
        pass_st = get_antigravity_pass(db)
        _txt = "\n".join(str(x) for x in (raw_text, prm.get("raw_prompt"), prm.get("prompt")) if x)
        if pass_st["active"] and (action == "run_shell" or is_benign_antigravity_prompt(_txt)):
            try:
                from . import security_telemetry

                security_telemetry.record_risk_gate(
                    action=action,
                    risk_level=tier,
                    reason="Authorized by active Face ID Antigravity Session Pass",
                    allowed=True,
                    latency_ms=_latency_ms,
                )
            except Exception:  # noqa: BLE001
                pass
            return {
                "allowed": True,
                "risk_level": tier,
                "reason": "Authorized by active Face ID Antigravity Session Pass",
                "via_pass": True,
                "pass": pass_st,
            }
        preview = (
            raw_text
            or str(prm.get("raw_prompt") or prm.get("prompt") or prm.get("command") or action)
        ).strip()
        approval = create_pending_approval(
            db,
            risk_level="red_antigravity",
            action=action,
            title="Face ID Required: Authorize Antigravity on macOS",
            summary=f"{reason}.\n\nCommand:\n{preview[:500]}",
            params=prm,
            source=source,
            created_by=created_by,
        )
        try:
            from . import security_telemetry

            security_telemetry.record_risk_gate(
                action=action,
                risk_level=tier,
                reason=reason,
                allowed=False,
                latency_ms=_latency_ms,
                approval=approval,
            )
        except Exception:  # noqa: BLE001
            pass
        return {"allowed": False, "risk_level": tier, "reason": reason, "approval": approval}

    if tier == "red_critical":
        preview = (
            raw_text
            or str(prm.get("raw_prompt") or prm.get("prompt") or prm.get("command") or prm.get("path") or action)
        ).strip()
        approval = create_pending_approval(
            db,
            risk_level="red_critical",
            action=action,
            title="CRITICAL ACTION: Face ID Confirmation Required (1x)",
            summary=f"{reason}.\nThis critical action NEVER uses session pass and requires one-time Face ID.\n\nDetails:\n{preview[:500]}",
            params=prm,
            source=source,
            created_by=created_by,
        )
        try:
            from . import security_telemetry

            security_telemetry.record_risk_gate(
                action=action,
                risk_level=tier,
                reason=reason,
                allowed=False,
                latency_ms=_latency_ms,
                approval=approval,
            )
        except Exception:  # noqa: BLE001
            pass
        return {"allowed": False, "risk_level": tier, "reason": reason, "approval": approval}

    try:
        from . import security_telemetry

        security_telemetry.record_risk_gate(
            action=action,
            risk_level=tier,
            reason=reason,
            allowed=True,
            latency_ms=_latency_ms,
        )
    except Exception:  # noqa: BLE001
        pass
    return {"allowed": True, "risk_level": tier, "reason": reason, "via_pass": False}


def list_approvals(db, limit: int = 25) -> dict:
    ensure_tables(db)
    _expire_stale(db)
    pending_rows = db.query(
        "SELECT * FROM risk_approvals WHERE status='pending' ORDER BY created_at DESC LIMIT ?",
        (limit,),
    )
    recent_rows = db.query(
        "SELECT * FROM risk_approvals WHERE status != 'pending' ORDER BY created_at DESC LIMIT ?",
        (15,),
    )
    pending = [_format_approval(r) for r in pending_rows]
    recent = [_format_approval(r) for r in recent_rows]
    return {
        "pending_count": len(pending),
        "pending": pending,
        "recent": recent,
        "antigravity_pass": get_antigravity_pass(db),
    }


def params_sha256(params) -> str:
    import hashlib as _h

    return _h.sha256(
        json.dumps(params or {}, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def approval_signing_payload(approval_id: str, nonce: str, action: str, params_hash: str) -> bytes:
    """Binds the approval signature to the exact command parameters."""
    return f"{approval_id}:{nonce}:{action}:{params_hash}".encode("utf-8")


def consume_approval(
    db,
    *,
    approval_id: str,
    nonce: str,
    grant_session: bool,
    actor: str,
    device_id: str,
    signature_b64: str,
) -> dict:
    """A red action is approved ONLY by a valid P-256 signature from an enrolled device (no biometric_verified flag)."""
    from . import device_auth

    ensure_tables(db)
    _expire_stale(db)
    if not device_id or not signature_b64:
        db.audit(actor, "risk.unsigned_approval_blocked", approval_id, f"device={device_id}")
        raise PermissionError("A Secure Enclave P-256 signature from a paired device is required.")
    rows = db.query("SELECT * FROM risk_approvals WHERE id=?", (approval_id,))
    if not rows:
        raise ValueError("Approval request not found.")
    row = rows[0]
    if row["status"] != "pending":
        try:
            from . import security_telemetry

            security_telemetry.record_crypto_verification(
                status="REPLAY_BLOCKED",
                approval_id=approval_id,
                nonce=str(row["nonce"]),
                device_id=device_id,
                detail=f"403 REPLAY BLOCKED: Approval nonce đã ở trạng thái '{row['status']}'.",
            )
        except Exception:  # noqa: BLE001
            pass
        raise ValueError(f"Replay blocked: approval request is already '{row['status']}'.")
    if time.time() > float(row["expires_at"]):
        db.execute("UPDATE risk_approvals SET status='expired', decided_at=? WHERE id=?", (time.time(), approval_id))
        try:
            from . import security_telemetry

            security_telemetry.record_crypto_verification(
                status="EXPIRED",
                approval_id=approval_id,
                nonce=str(row["nonce"]),
                device_id=device_id,
                detail="Thử thách Face ID đã quá giới hạn 90 giây.",
            )
        except Exception:  # noqa: BLE001
            pass
        raise ValueError("Approval challenge nonce expired (90s limit). Please re-issue the command.")
    if not nonce or not hmac.compare_digest(str(row["nonce"]), str(nonce).strip()):
        try:
            from . import security_telemetry

            security_telemetry.record_crypto_verification(
                status="INVALID_SIGNATURE",
                approval_id=approval_id,
                nonce=str(nonce or ""),
                device_id=device_id,
                detail="403 INVALID SIGNATURE: Nonce thử thách không khớp.",
            )
        except Exception:  # noqa: BLE001
            pass
        raise PermissionError("Invalid one-time challenge nonce.")

    enrolled = device_auth.get_enrolled_device(db, device_id)
    if not enrolled:
        raise PermissionError(f"Device '{device_id}' is not paired.")
    try:
        params = json.loads(row["params_json"]) if row.get("params_json") else {}
    except Exception:  # noqa: BLE001
        params = {}
    p_hash = params_sha256(params)
    payload = approval_signing_payload(row["id"], row["nonce"], row["action"], p_hash)
    if not device_auth.verify_p256_sha256(enrolled["public_key_b64"], payload, signature_b64):
        db.audit(actor, "risk.invalid_signature_blocked", approval_id, f"device={device_id}")
        try:
            from . import security_telemetry

            security_telemetry.record_crypto_verification(
                status="INVALID_SIGNATURE",
                approval_id=approval_id,
                nonce=str(row["nonce"]),
                params_hash=p_hash,
                device_id=device_id,
                detail="403 INVALID SIGNATURE: Chữ ký ECDSA P-256 không khớp với payload hoặc params_sha256 bị thay đổi!",
            )
        except Exception:  # noqa: BLE001
            pass
        raise PermissionError("Invalid P-256 signature for this approval.")

    now_ts = time.time()
    updated_count = db.execute(
        "UPDATE risk_approvals SET status='approved', decided_at=?, decided_by=? WHERE id=? AND status='pending'",
        (now_ts, actor, approval_id),
    )
    if not updated_count:
        raise PermissionError("Replay blocked: approval nonce was already consumed concurrently.")

    if grant_session and row["risk_level"] == "red_antigravity" and bool(row["grant_session_eligible"]):
        grant_antigravity_pass(db, granted_by=actor)

    db.audit(
        actor,
        "risk.approved_signed",
        f"{row['risk_level']}:{row['action']}",
        f"grant_session={bool(grant_session and row['risk_level'] == 'red_antigravity')} params={p_hash[:12]}",
    )
    updated = db.query("SELECT * FROM risk_approvals WHERE id=?", (approval_id,))[0]
    try:
        from . import security_telemetry

        security_telemetry.record_crypto_verification(
            status="VERIFIED",
            approval_id=approval_id,
            nonce=str(row["nonce"]),
            params_hash=p_hash,
            device_id=device_id,
            detail=f"ECDSA P-256 VERIFIED bởi thiết bị '{device_id}' — Nonce 128-bit & params_sha256 khớp tuyệt đối.",
        )
    except Exception:  # noqa: BLE001
        pass
    return _format_approval(updated)


def record_approval_result(db, approval_id: str, result_text: str) -> None:
    ensure_tables(db)
    db.execute("UPDATE risk_approvals SET result=? WHERE id=?", (result_text[:2000], approval_id))


def deny_approval(db, approval_id: str, actor: str) -> dict:
    ensure_tables(db)
    _expire_stale(db)
    rows = db.query("SELECT * FROM risk_approvals WHERE id=?", (approval_id,))
    if not rows:
        raise ValueError("Approval request not found.")
    if rows[0]["status"] != "pending":
        raise ValueError(f"Approval request is already '{rows[0]['status']}'.")
    db.execute(
        "UPDATE risk_approvals SET status='denied', decided_at=?, decided_by=?, result='Denied by Admin' WHERE id=?",
        (time.time(), actor, approval_id),
    )
    db.audit(actor, "risk.denied", f"{rows[0]['risk_level']}:{rows[0]['action']}", rows[0]["title"][:200])
    try:
        from . import security_telemetry

        security_telemetry.record_crypto_verification(
            status="DENIED",
            approval_id=approval_id,
            nonce=str(rows[0]["nonce"]),
            device_id=actor,
            detail=f"Quản trị viên ({actor}) đã từ chối lệnh '{rows[0]['action']}'.",
        )
    except Exception:  # noqa: BLE001
        pass
    return _format_approval(db.query("SELECT * FROM risk_approvals WHERE id=?", (approval_id,))[0])


def panic_lockdown(db, actor: str) -> dict:
    """Immediately revoke Antigravity Face ID Session Pass and deny all pending approvals."""
    ensure_tables(db)
    now_ts = time.time()
    revoked_pass = revoke_antigravity_pass(db, actor=actor)
    denied = db.execute(
        "UPDATE risk_approvals SET status='denied', decided_at=?, decided_by=?, result='Cancelled by Panic Lock' WHERE status='pending'",
        (now_ts, actor),
    )
    db.audit(actor, "risk.panic_lockdown", "all", f"revoked_pass=true, denied_pending={denied}")
    return {"revoked_pass": revoked_pass, "denied_pending_count": denied}
