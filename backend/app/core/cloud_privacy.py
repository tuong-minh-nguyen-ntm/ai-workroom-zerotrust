"""Data minimisation & PII redaction before optional cloud escalation."""
from __future__ import annotations

import re

CLOUD_SAFE_TOOLS = {"web_search"}
_PATTERNS = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "<email>"),
    (re.compile(r"(?<!\d)(?:\+?\d[\s().-]?){9,14}\d(?!\d)"), "<phone>"),
    (re.compile(r"/Users/[^/\s]+"), "/Users/<user>"),
    (re.compile(r"\b[\w-]+\.ts\.net\b"), "<tailnet-host>"),
    (re.compile(r"\b(?:100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}|(?:192\.168|10\.\d{1,3})\.\d{1,3}\.\d{1,3})\b"), "<ip>"),
    (re.compile(r"\b[A-Za-z0-9_\-]{28,}\b"), "<secret?>"),
]


def redact(text: str) -> str:
    for rx, repl in _PATTERNS:
        text = rx.sub(repl, text or "")
    return text


def build_prompt(goal: str, steps: list[dict], *, include_private: bool = False) -> str:
    keep = [s for s in steps if s.get("ok") and (include_private or s.get("tool") in CLOUD_SAFE_TOOLS)]
    lines = "\n".join(f"- {s['tool']}: {redact(str(s['output']))[:400]}" for s in keep) or "(no shareable tool data)"
    return (
        f"Mục tiêu người dùng: {redact(goal)}\nDữ liệu công khai thu thập được:\n{lines}\n"
        "Trả lời ngắn gọn, chính xác bằng tiếng Việt. Chỉ dùng số liệu có trong dữ liệu trên; nếu thiếu thì nói thiếu."
    )
