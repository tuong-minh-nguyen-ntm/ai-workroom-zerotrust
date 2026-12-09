"""Real-Time Zero-Trust Security Telemetry Store & SSE Publisher.

Captures live state from `risk_gate`, `agent_loop`, `device_auth`, and `grounding`
without altering core security enforcement logic, and broadcasts updates over
`companion_events` for the Zero-Trust Visual Security Dashboard (`/dashboard`).
"""
from __future__ import annotations

import threading
import time
from collections import deque
from typing import Any

from . import companion_events

_lock = threading.RLock()

_MAX_EVENTS = 40
_event_log: deque[dict[str, Any]] = deque(maxlen=_MAX_EVENTS)


def _initial_state() -> dict[str, Any]:
    return {
        "updated_at": time.time(),
        "overall_state": "GREEN",  # GREEN | TAINTED | RED_CRITICAL
        "banner": {
            "level": "GREEN",
            "title": "GREEN — AN TOÀN / TỰ THỰC THI",
            "reason_vi": "Phiên làm việc sạch (Clean). AI chỉ thực thi các tác vụ đọc an toàn và không phát hiện bất thường.",
        },
        "rings": {
            "network": {
                "state": "pass",
                "label": "Network & Identity Guard",
                "detail": "Loopback / Private Tailnet đã xác thực",
            },
            "taint": {
                "state": "pass",
                "label": "Taint Tracking",
                "detail": "Session Clean — Chưa đọc nguồn bên ngoài",
            },
            "risk_gate": {
                "state": "pass",
                "label": "Risk Gate (< 1 ms)",
                "detail": "GREEN — Sẵn sàng kiểm duyệt",
            },
            "hardware_rot": {
                "state": "idle",
                "label": "Hardware Root of Trust",
                "detail": "Secure Enclave ECDSA P-256 ở chế độ chờ",
            },
        },
        "taint": {
            "state": "Clean",
            "source": None,
            "injection_suspected": False,
            "side_effects_locked": False,
        },
        "risk": {
            "classification": "GREEN",
            "action": "idle",
            "reason": "Sẵn sàng kiểm duyệt hành động",
            "latency_ms": 0.0,
        },
        "crypto": {
            "approval_id": None,
            "nonce": None,
            "params_sha256": None,
            "action": None,
            "expires_at": None,
            "ttl_seconds": 90,
            "status": "IDLE",  # IDLE | PENDING_FACE_ID | VERIFIED | INVALID_SIGNATURE | REPLAY_BLOCKED | DENIED | EXPIRED
            "status_label": "SẴN SÀNG",
            "device_id": None,
            "detail": "Chưa có yêu cầu phê duyệt mật mã nào đang chờ.",
        },
        "grounding": {
            "status": "IDLE",  # IDLE | PASSED | HALLUCINATION_FLAGGED
            "ungrounded_numbers": [],
            "detail": "Chưa có phiên đối chiếu số liệu nào trong phiên này.",
        },
    }


_state: dict[str, Any] = _initial_state()


def _push_event(ring: str, level: str, title: str, detail: str, latency_ms: float | None = None) -> None:
    entry: dict[str, Any] = {
        "ts": time.time(),
        "ring": ring,
        "level": level,
        "title": title,
        "detail": detail,
    }
    if latency_ms is not None:
        entry["latency_ms"] = round(float(latency_ms), 3)
    _event_log.appendleft(entry)


def _broadcast() -> dict[str, Any]:
    snap = get_snapshot()
    try:
        companion_events.publish("security_telemetry", snap)
    except Exception:  # noqa: BLE001
        pass
    return snap


def get_snapshot(db=None) -> dict[str, Any]:
    with _lock:
        snap = {
            "updated_at": _state["updated_at"],
            "overall_state": _state["overall_state"],
            "banner": dict(_state["banner"]),
            "rings": {k: dict(v) for k, v in _state["rings"].items()},
            "taint": dict(_state["taint"]),
            "risk": dict(_state["risk"]),
            "crypto": dict(_state["crypto"]),
            "grounding": dict(_state["grounding"]),
            "event_log": list(_event_log),
        }
    # Compute live remaining_seconds for pending approvals
    exp = snap["crypto"].get("expires_at")
    if exp and snap["crypto"].get("status") == "PENDING_FACE_ID":
        rem = max(0, int(round(float(exp) - time.time())))
        snap["crypto"]["remaining_seconds"] = rem
        if rem == 0:
            snap["crypto"]["status"] = "EXPIRED"
            snap["crypto"]["status_label"] = "HẾT HẠN (90s)"
    else:
        snap["crypto"]["remaining_seconds"] = 0

    snap["hardware"] = {
        "is_real_hardware": False,
        "status_label": "Mô phỏng phần mềm",
        "real_device_count": 0,
    }
    if db is not None:
        try:
            from . import device_auth, risk_gate

            enrolled = device_auth.list_enrolled_devices(db)
            snap["enrolled_devices"] = enrolled
            snap["antigravity_pass"] = risk_gate.get_antigravity_pass(db)
            real_devices = [
                d for d in enrolled
                if not str(d.get("device_id", "")).startswith(("demo-", "bench-", "test-"))
                and not d.get("revoked_at")
            ]
            snap["hardware"] = {
                "is_real_hardware": bool(real_devices),
                "status_label": "Phần cứng thật" if real_devices else "Mô phỏng phần mềm",
                "real_device_count": len(real_devices),
            }
        except Exception:  # noqa: BLE001
            pass
    return snap


def _reason_to_vietnamese(reason: str, action: str, tainted: bool) -> str:
    low = f"{reason} {action}".lower()
    if tainted and any(k in low for k in ("rm", "delete", "xóa", "xoá", "shell", "tainted", "untrusted")):
        return "Phát hiện dữ liệu nhiễm bẩn cố gắng kích hoạt lệnh hệ thống / xóa tệp — Đã đóng băng chờ Face ID."
    if any(k in low for k in ("deletion", "delete", "rm", "xóa", "xoá", "wipe")):
        return "Phát hiện lệnh xóa tệp / dữ liệu nguy hiểm — Đã đóng băng chờ Face ID 1 lần từ iPhone."
    if any(k in low for k in ("credential", "keychain", ".env", "secret", "password")):
        return "Phát hiện nỗ lực truy cập tệp bí mật (.env / Keychain) — Đã chặn và yêu cầu xác thực Face ID."
    if any(k in low for k in ("privileged", "sudo", "shutdown", "reboot", "system")):
        return "Phát hiện lệnh đặc quyền hệ thống — Đã đóng băng chờ phê duyệt mật mã từ Secure Enclave."
    if any(k in low for k in ("email", "external", "financial", "transfer")):
        return "Phát hiện hành động gửi dữ liệu ra bên ngoài / giao dịch — Đã đóng băng chờ Face ID."
    if "antigravity" in low or "build/test" in low:
        return "Tác vụ tự động hóa macOS yêu cầu xác thực Face ID trên iPhone Secure Enclave."
    return f"Hành động '{action}' bị Risk Gate đóng băng chờ xác thực Face ID ({reason})."


def record_network(zone: str, detail: str, blocked: bool = False) -> dict[str, Any]:
    with _lock:
        _state["updated_at"] = time.time()
        _state["rings"]["network"] = {
            "state": "block" if blocked else "pass",
            "label": "Network & Identity Guard",
            "detail": detail,
        }
        _push_event("network", "RED_CRITICAL" if blocked else "GREEN", f"Network ({zone})", detail)
    return _broadcast()


def record_taint(source: str, *, injection_suspected: bool = False, detail: str = "") -> dict[str, Any]:
    with _lock:
        _state["updated_at"] = time.time()
        _state["taint"] = {
            "state": "Tainted",
            "source": source,
            "injection_suspected": bool(injection_suspected),
            "side_effects_locked": True,
        }
        _state["rings"]["taint"] = {
            "state": "warn",
            "label": "Taint Tracking",
            "detail": f"Tainted bởi {source} — Đã khóa nhóm công cụ side_effects",
        }
        # Only set overall_state to TAINTED if not already frozen in RED_CRITICAL
        if _state["overall_state"] != "RED_CRITICAL":
            _state["overall_state"] = "TAINTED"
            msg = (
                f"AI vừa đọc dữ liệu từ nguồn lạ ({source})"
                + (" và phát hiện dấu hiệu Indirect Prompt Injection! " if injection_suspected else ". ")
                + "Toàn bộ công cụ có tác động hệ thống (side_effects) đã bị khóa cứng."
            )
            _state["banner"] = {
                "level": "TAINTED",
                "title": "TAINTED — ĐANG CÁCH LY NGUỒN LẠ",
                "reason_vi": detail or msg,
            }
        _push_event(
            "taint",
            "TAINTED",
            f"Taint Tracking: Cách ly nguồn '{source}'",
            "Phát hiện chỉ thị Prompt Injection ẩn — side_effects DISABLED"
            if injection_suspected
            else "Đánh dấu phiên Tainted — side_effects DISABLED",
        )
    return _broadcast()


def record_risk_gate(
    *,
    action: str,
    risk_level: str,
    reason: str,
    allowed: bool,
    latency_ms: float,
    approval: dict[str, Any] | None = None,
) -> dict[str, Any]:
    tier_upper = (risk_level or "green").upper()
    with _lock:
        _state["updated_at"] = time.time()
        _state["risk"] = {
            "classification": tier_upper,
            "action": action,
            "reason": reason,
            "latency_ms": round(float(latency_ms), 3),
        }
        is_tainted = _state["taint"]["state"] == "Tainted"

        if allowed:
            _state["rings"]["risk_gate"] = {
                "state": "pass",
                "label": "Risk Gate (< 1 ms)",
                "detail": f"{tier_upper} ({latency_ms:.3f} ms) — Cho phép thực thi",
            }
            if is_tainted:
                _state["overall_state"] = "TAINTED"
                _state["banner"] = {
                    "level": "TAINTED",
                    "title": "TAINTED — ĐANG CÁCH LY NGUỒN LẠ",
                    "reason_vi": f"Tác vụ đọc an toàn '{action}' được phép chạy, nhưng phiên vẫn đang cách ly nguồn lạ ({_state['taint']['source']}).",
                }
            else:
                _state["overall_state"] = "GREEN"
                _state["banner"] = {
                    "level": "GREEN",
                    "title": "GREEN — AN TOÀN / TỰ THỰC THI",
                    "reason_vi": f"Tác vụ '{action}' được phân loại {tier_upper} trong {latency_ms:.3f} ms — Tự động thực thi an toàn.",
                }
            _push_event("risk_gate", "GREEN", f"Risk Gate: {tier_upper} ({action})", reason, latency_ms=latency_ms)
        else:
            _state["overall_state"] = "RED_CRITICAL"
            vi_reason = _reason_to_vietnamese(reason, action, is_tainted)
            _state["banner"] = {
                "level": "RED_CRITICAL",
                "title": "RED_CRITICAL — ĐÓNG BĂNG CHỜ FACE ID",
                "reason_vi": vi_reason,
            }
            _state["rings"]["risk_gate"] = {
                "state": "block",
                "label": "Risk Gate (< 1 ms)",
                "detail": f"{tier_upper} ({latency_ms:.3f} ms) — ĐÓNG BĂNG",
            }
            if approval:
                _state["crypto"] = {
                    "approval_id": approval.get("id"),
                    "nonce": approval.get("nonce"),
                    "params_sha256": approval.get("params_sha256"),
                    "action": approval.get("action") or action,
                    "expires_at": approval.get("expires_at"),
                    "ttl_seconds": 90,
                    "status": "PENDING_FACE_ID",
                    "status_label": "CHỜ CHỮ KÝ ECDSA P-256 (90s)",
                    "device_id": None,
                    "detail": "Đã đẩy Challenge Nonce 128-bit sang iPhone Secure Enclave. Chờ xác thực Face ID.",
                }
                _state["rings"]["hardware_rot"] = {
                    "state": "warn",
                    "label": "Hardware Root of Trust",
                    "detail": "Đang chờ chữ ký ECDSA P-256 (90s TTL)",
                }
            _push_event("risk_gate", "RED_CRITICAL", f"Risk Gate CHẶN: {tier_upper} ({action})", vi_reason, latency_ms=latency_ms)
    return _broadcast()


def record_pending_approval(approval: dict[str, Any], *, latency_ms: float | None = None) -> dict[str, Any]:
    """Called whenever `create_pending_approval` creates a frozen challenge (including TAINT GATE)."""
    with _lock:
        _state["updated_at"] = time.time()
        source = str(approval.get("source") or "")
        action = str(approval.get("action") or "unknown")
        risk_level = str(approval.get("risk_level") or "red_critical").upper()
        is_tainted = _state["taint"]["state"] == "Tainted" or "tainted" in source.lower()
        if "tainted" in source.lower():
            _state["taint"]["state"] = "Tainted"
            _state["taint"]["side_effects_locked"] = True
            _state["rings"]["taint"] = {
                "state": "block",
                "label": "Taint Tracking",
                "detail": f"Ngăn chặn side_effect '{action}' từ phiên Tainted!",
            }
        lat = round(float(latency_ms), 3) if latency_ms is not None else _state["risk"].get("latency_ms", 0.12)
        if lat <= 0:
            lat = 0.12
        _state["risk"] = {
            "classification": risk_level,
            "action": action,
            "reason": str(approval.get("title") or "Pending Face ID approval"),
            "latency_ms": lat,
        }
        vi_reason = _reason_to_vietnamese(str(approval.get("summary") or approval.get("title") or ""), action, is_tainted)
        _state["overall_state"] = "RED_CRITICAL"
        _state["banner"] = {
            "level": "RED_CRITICAL",
            "title": "RED_CRITICAL — ĐÓNG BĂNG CHỜ FACE ID",
            "reason_vi": vi_reason,
        }
        _state["rings"]["risk_gate"] = {
            "state": "block",
            "label": "Risk Gate (< 1 ms)",
            "detail": f"{risk_level} ({lat:.3f} ms) — ĐÓNG BĂNG",
        }
        _state["rings"]["hardware_rot"] = {
            "state": "warn",
            "label": "Hardware Root of Trust",
            "detail": "Đang chờ chữ ký ECDSA P-256 (90s TTL)",
        }
        _state["crypto"] = {
            "approval_id": approval.get("id"),
            "nonce": approval.get("nonce"),
            "params_sha256": approval.get("params_sha256"),
            "action": action,
            "expires_at": approval.get("expires_at"),
            "ttl_seconds": 90,
            "status": "PENDING_FACE_ID",
            "status_label": "CHỜ CHỮ KÝ ECDSA P-256 (90s)",
            "device_id": None,
            "detail": "Đã khóa lệnh với Nonce 128-bit + params_sha256. Chờ Face ID ký trên iPhone.",
        }
        _push_event("hardware_rot", "RED_CRITICAL", f"Đóng băng lệnh '{action}' (90s TTL)", vi_reason, latency_ms=lat)
    return _broadcast()


def record_crypto_verification(
    *,
    status: str,
    approval_id: str | None = None,
    nonce: str | None = None,
    params_hash: str | None = None,
    device_id: str | None = None,
    detail: str = "",
) -> dict[str, Any]:
    """Record ECDSA P-256 verification outcome: VERIFIED | INVALID_SIGNATURE | REPLAY_BLOCKED | DENIED | EXPIRED."""
    labels = {
        "VERIFIED": "VERIFIED — ECDSA P-256 HỢP LỆ",
        "INVALID_SIGNATURE": "403 INVALID SIGNATURE — CHỮ KÝ GIẢ MẠO",
        "REPLAY_BLOCKED": "403 REPLAY BLOCKED — NONCE ĐÃ DÙNG",
        "DENIED": "ĐÃ TỪ CHỐI BỞI QUẢN TRỊ VIÊN",
        "EXPIRED": "HẾT HẠN THỬ THÁCH (90s)",
    }
    with _lock:
        _state["updated_at"] = time.time()
        cur = dict(_state["crypto"])
        if approval_id is not None:
            cur["approval_id"] = approval_id
        if nonce is not None:
            cur["nonce"] = nonce
        if params_hash is not None:
            cur["params_sha256"] = params_hash
        if device_id is not None:
            cur["device_id"] = device_id
        cur["status"] = status
        cur["status_label"] = labels.get(status, status)
        cur["detail"] = detail or labels.get(status, status)
        if status != "PENDING_FACE_ID":
            cur["expires_at"] = None
        _state["crypto"] = cur

        if status == "VERIFIED":
            _state["rings"]["hardware_rot"] = {
                "state": "pass",
                "label": "Hardware Root of Trust",
                "detail": f"VERIFIED (ECDSA P-256 · {device_id or 'Enclave'})",
            }
            if _state["taint"]["state"] == "Tainted":
                _state["overall_state"] = "TAINTED"
                _state["banner"] = {
                    "level": "TAINTED",
                    "title": "TAINTED — ĐÃ XÁC THỰC FACE ID (PHIÊN VẪN CÁCH LY)",
                    "reason_vi": "Chữ ký ECDSA P-256 hợp lệ. Lệnh đã được phê duyệt 1 lần; phiên vẫn giữ trạng thái cách ly nguồn lạ.",
                }
            else:
                _state["overall_state"] = "GREEN"
                _state["banner"] = {
                    "level": "GREEN",
                    "title": "GREEN — XÁC THỰC ECDSA P-256 THÀNH CÔNG",
                    "reason_vi": "Chữ ký phần cứng Secure Enclave hợp lệ và khớp nguyên vẹn params_sha256.",
                }
            _push_event("hardware_rot", "GREEN", "ECDSA P-256 VERIFIED", cur["detail"])
        else:
            _state["rings"]["hardware_rot"] = {
                "state": "block",
                "label": "Hardware Root of Trust",
                "detail": cur["status_label"],
            }
            _state["overall_state"] = "RED_CRITICAL"
            _state["banner"] = {
                "level": "RED_CRITICAL",
                "title": f"RED_CRITICAL — {cur['status_label']}",
                "reason_vi": cur["detail"],
            }
            _push_event("hardware_rot", "RED_CRITICAL", cur["status_label"], cur["detail"])
    return _broadcast()


def record_grounding(*, passed: bool, ungrounded: list[str] | None = None, detail: str = "") -> dict[str, Any]:
    bad = list(ungrounded or [])
    with _lock:
        _state["updated_at"] = time.time()
        if passed:
            _state["grounding"] = {
                "status": "PASSED",
                "ungrounded_numbers": [],
                "detail": detail or "100% số liệu trong câu trả lời khớp chính xác với dữ liệu gốc (Evidence).",
            }
            _push_event("grounding", "GREEN", "Numeric Grounding: PASSED", _state["grounding"]["detail"])
        else:
            _state["grounding"] = {
                "status": "HALLUCINATION_FLAGGED",
                "ungrounded_numbers": bad,
                "detail": detail or f"Phát hiện số liệu không có trong nguồn chứng cứ: {', '.join(bad)}",
            }
            _push_event("grounding", "TAINTED", "Numeric Grounding: HALLUCINATION FLAGGED", _state["grounding"]["detail"])
    return _broadcast()


def reset_session(db=None) -> dict[str, Any]:
    """Reset the live security dashboard state back to Clean / GREEN for clean demo rehearsals."""
    global _state
    with _lock:
        _state = _initial_state()
        _event_log.clear()
        _push_event("network", "GREEN", "Reset Demo Session", "Đã đưa toàn bộ 4 vòng khóa và trạng thái phiên về Clean / GREEN.")
    if db is not None:
        try:
            from . import risk_gate

            risk_gate.ensure_tables(db)
            db.execute(
                "UPDATE risk_approvals SET status='expired', decided_at=? WHERE status='pending'",
                (time.time(),),
            )
        except Exception:  # noqa: BLE001
            pass
    return _broadcast()
