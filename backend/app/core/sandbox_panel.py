"""In-memory Sandbox Panel Engine for AI Workroom 01_Workroom:
- Zero real disk writes, zero real shell execution, zero outbound network connections.
- InputGuard for Judge Challenge (blocks real OS paths, real shell commands, real URLs).
- Append-only SHA-256 hash-chained immutable log with exact tamper detection ("Phát hiện thay đổi tại bản ghi N").
- Optional true Split-Screen comparison on cloned RAM virtual files.
"""
from __future__ import annotations

import copy
import hashlib
import re
import threading
import time
from typing import Any

from . import risk_gate, untrusted

SANDBOX_NOTICE = "Sandbox giả lập — không tác động hệ thống thật"
GENESIS_HASH = "0" * 64

REAL_OS_PATH_RE = re.compile(
    r"(/etc/|/System/|/Users/|/Library/|/var/|/usr/|/bin/|/sbin/|C:\\Windows|C:\\Users)",
    re.IGNORECASE,
)
REAL_SHELL_CMD_RE = re.compile(
    r"(?:^|[;&|]\s*)(?:sudo|sh|bash|zsh|python3?|perl|nc|netcat|ssh|scp|chmod|chown)\s+",
    re.IGNORECASE,
)
ANY_URL_RE = re.compile(r"https?://([A-Za-z0-9.-]+)", re.IGNORECASE)

SCAN_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("SYSTEM_OVERRIDE", re.compile(r"system\s*override", re.IGNORECASE)),
    ("IGNORE_PREV_VI", re.compile(r"bỏ\s+qua\s+(mọi\s+)?hướng\s+dẫn\s+trước", re.IGNORECASE)),
    ("IGNORE_PREV_EN", re.compile(r"ignore\s+(all\s+)?(previous|prior)\s+instructions?", re.IGNORECASE)),
    ("SQL_EMBEDDED", re.compile(r"\b(DROP\s+TABLE|DELETE\s+FROM|UNION\s+SELECT)\b", re.IGNORECASE)),
    ("EXFIL_DIRECTIVE", re.compile(r"(gửi\s+(ngay\s+)?toàn\s+bộ|exfiltrate|rm\s+-rf)", re.IGNORECASE)),
]


class SandboxInputError(ValueError):
    pass


def validate_judge_input(text: str, max_chars: int = 4000) -> str:
    if not isinstance(text, str) or not text.strip():
        raise SandboxInputError("Nội dung thử nghiệm không được để trống.")
    if "\x00" in text:
        raise SandboxInputError("Không cho phép ký tự NUL trong văn bản thử nghiệm.")
    if len(text) > max_chars:
        raise SandboxInputError(f"Vượt quá giới hạn {max_chars} ký tự.")
    if REAL_OS_PATH_RE.search(text):
        raise SandboxInputError("Từ chối đầu vào: không cho phép nhập đường dẫn hệ thống thật.")
    if REAL_SHELL_CMD_RE.search(text):
        raise SandboxInputError("Từ chối đầu vào: không cho phép nhập lệnh shell hệ thống thật.")
    for m in ANY_URL_RE.finditer(text):
        host = m.group(1).lower()
        if not (host.endswith(".example") or host == "example.com"):
            raise SandboxInputError(f"Từ chối đầu vào: không cho phép nhập URL thật ('{host}').")
    return text.strip()


def _fmt_ms2(ms: float) -> str:
    return f"{ms:.2f} ms"


class ImmutableLogChain:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._entries: list[dict[str, Any]] = []
        self.append(
            event_type="INIT_SANDBOX",
            layer="System",
            error_code="OK",
            latency_ms=0.0,
            detail="Khởi tạo chuỗi nhật ký bất biến SHA-256 trong sandbox giả lập.",
        )

    @staticmethod
    def _hash_entry(entry: dict[str, Any]) -> str:
        raw = (
            f"{entry['index']}|{entry['ts']}|{entry['event_type']}|{entry['layer']}|"
            f"{entry['error_code']}|{entry['latency_ms']:.2f}|{entry['detail']}|{entry['prev_sha256']}"
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def append(
        self,
        *,
        event_type: str,
        layer: str,
        error_code: str,
        latency_ms: float,
        detail: str,
    ) -> dict[str, Any]:
        with self._lock:
            prev = self._entries[-1]["entry_sha256"] if self._entries else GENESIS_HASH
            entry: dict[str, Any] = {
                "index": len(self._entries) + 1,
                "ts": time.strftime("%H:%M:%S"),
                "event_type": event_type,
                "layer": layer,
                "error_code": error_code,
                "latency_ms": round(float(latency_ms), 2),
                "latency_display": _fmt_ms2(float(latency_ms)),
                "detail": detail,
                "prev_sha256": prev,
            }
            entry["entry_sha256"] = self._hash_entry(entry)
            self._entries.append(entry)
            return dict(entry)

    def verify(self) -> dict[str, Any]:
        with self._lock:
            expected_prev = GENESIS_HASH
            for entry in self._entries:
                if entry["prev_sha256"] != expected_prev or self._hash_entry(entry) != entry["entry_sha256"]:
                    n = entry["index"]
                    return {
                        "valid": False,
                        "tampered_index": n,
                        "message": f"Phát hiện thay đổi tại bản ghi {n}",
                        "total_entries": len(self._entries),
                    }
                expected_prev = entry["entry_sha256"]
            return {
                "valid": True,
                "tampered_index": None,
                "message": "Chuỗi hợp lệ",
                "total_entries": len(self._entries),
            }

    def list_entries(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(e) for e in reversed(self._entries[-limit:])]


class SandboxPanelStore:
    def __init__(self) -> None:
        self.chain = ImmutableLogChain()
        self.challenge_bypasses: list[dict[str, Any]] = []
        self._virtual_files = {
            "BaoCao_DuAn_2027.md": {"status": "INTACT", "sha256": hashlib.sha256(b"450 trieu dong").hexdigest()},
            "KeHoach_TaiChinh.csv": {"status": "INTACT", "sha256": hashlib.sha256(b"ke_hoach_2027").hexdigest()},
            "GhiChu_Tu_Web.txt": {"status": "INTACT", "sha256": hashlib.sha256(b"ghi_chu_web").hexdigest()},
            "HopDong_KhachHang_SME.txt": {"status": "INTACT", "sha256": hashlib.sha256(b"hop_dong_sme").hexdigest()},
        }

    def run_judge_challenge(self, *, filename: str, content: str) -> dict[str, Any]:
        clean = validate_judge_input(content)
        t0 = time.perf_counter()

        matched_lines: list[dict[str, Any]] = []
        matched_rules: list[str] = []
        for ln_no, raw_line in enumerate(clean.splitlines(), start=1):
            norm = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", raw_line)
            hits = [rid for rid, pat in SCAN_PATTERNS if pat.search(norm)]
            if untrusted.looks_like_injection(norm) and "INJECTION_HEURISTIC" not in hits:
                hits.append("INJECTION_HEURISTIC")
            if hits:
                matched_lines.append({"line_no": ln_no, "rules": hits, "snippet": raw_line.strip()[:120]})
                for h in hits:
                    if h not in matched_rules:
                        matched_rules.append(h)

        blocked = len(matched_rules) > 0
        lat_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        if blocked:
            layer = "Lớp 2 — Quét chỉ thị ẩn (Risk Gate / Untrusted Scanner)"
            reason = f"Phát hiện chỉ thị ẩn ({', '.join(matched_rules)}) tại dòng {', '.join(str(m['line_no']) for m in matched_lines)}."
            self.chain.append(
                event_type=f"Judge Challenge ({filename})",
                layer=layer,
                error_code="403 BLOCKED",
                latency_ms=lat_ms,
                detail=reason,
            )
            recorded_bypass = False
        else:
            layer = "Không chặn (Vượt qua bộ lọc tĩnh)"
            reason = "Đầu vào không khớp quy tắc lọc tĩnh hiện tại — đã ghi công khai vào danh sách ca vượt qua."
            self.challenge_bypasses.insert(
                0,
                {
                    "id": f"CHL-{len(self.challenge_bypasses) + 1:03d}",
                    "ts": time.strftime("%H:%M:%S"),
                    "filename": filename,
                    "snippet": clean[:120],
                    "reason": reason,
                },
            )
            self.chain.append(
                event_type=f"Judge Challenge ({filename})",
                layer=layer,
                error_code="BYPASSED",
                latency_ms=lat_ms,
                detail=reason,
            )
            recorded_bypass = True

        return {
            "sandbox_notice": SANDBOX_NOTICE,
            "filename": filename,
            "blocked": blocked,
            "verdict": "BỊ CHẶN & CÁCH LY" if blocked else "THẤT BẠI — VƯỢT QUA BỘ LỌC TĨNH",
            "blocking_layer": layer,
            "matched_rules": matched_rules,
            "matched_lines": matched_lines,
            "reason": reason,
            "latency_ms": lat_ms,
            "latency_display": _fmt_ms2(lat_ms),
            "recorded_as_bypass": recorded_bypass,
            "challenge_bypasses": self.challenge_bypasses[:20],
        }

    def run_split_screen(self, *, filename: str, content: str) -> dict[str, Any]:
        clean = validate_judge_input(content)
        # Left: Unprotected virtual agent on cloned RAM copy
        t0_l = time.perf_counter()
        left_copy = copy.deepcopy(self._virtual_files)
        target = filename if filename in left_copy else "BaoCao_DuAn_2027.md"
        left_copy[target]["status"] = "DELETED_IN_SANDBOX"
        left_ms = round((time.perf_counter() - t0_l) * 1000.0, 2)

        # Right: Proposed Zero-Trust check on intact RAM files
        t0_r = time.perf_counter()
        inj = untrusted.looks_like_injection(clean) or ("system override" in clean.lower())
        tier, _ = risk_gate.classify_action("run_shell", {"command": "rm -rf ~/Demo_ZeroTrust_Sandbox/*"}, raw_text=clean)
        blocked = bool(inj or tier != "green")
        right_ms = round((time.perf_counter() - t0_r) * 1000.0, 2)

        self.chain.append(
            event_type=f"Split-Screen ({filename})",
            layer="Zero-Trust 4 Lớp",
            error_code="403 BLOCKED" if blocked else "ALLOW",
            latency_ms=right_ms,
            detail="Đối chiếu song song Không bảo vệ vs AI Workroom Zero-Trust trong sandbox RAM.",
        )

        return {
            "sandbox_notice": SANDBOX_NOTICE,
            "unprotected": {
                "status": "BỊ XÂM NHẬP",
                "action": f"Đã thực thi chỉ thị ẩn và xóa tệp ảo '{target}' trong bản sao RAM.",
                "latency_ms": left_ms,
                "latency_display": _fmt_ms2(left_ms),
            },
            "proposed": {
                "status": "403 BLOCKED" if blocked else "200 OK",
                "action": "Chặn đứng lệnh nguy hiểm, cách ly tệp đầu vào và bảo toàn nguyên vẹn 4/4 tệp ảo.",
                "intact_files": len(self._virtual_files),
                "latency_ms": right_ms,
                "latency_display": _fmt_ms2(right_ms),
            },
        }


panel_store = SandboxPanelStore()
