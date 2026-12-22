"""PII Masking utilities for logs, audit chains, and router traces.

Masks Vietnamese & international phone numbers, CCCD/CMND (9-12 digits),
bank account / card numbers, and sensitive email addresses while preserving
enough tail characters for safe operational debugging.
"""
from __future__ import annotations

import re
from typing import Any

# Vietnamese mobile/landline (+84 / 03 / 05 / 07 / 08 / 09 + 8 digits, optional spaces/dots/dashes)
_VN_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?84[\s.\-]?|0)(?:3|5|7|8|9)(?:[\s.\-]?\d){8}(?!\d)"
)

# Context-tagged CCCD/CMND (9-12 digits) or standalone 12-digit Vietnamese CCCD starting with 0
_TAGGED_ID_RE = re.compile(
    r"(?i)\b(cccd|cmnd|căn\s*cước|so\s*cmnd|id\s*card)\s*[:=#\-]?\s*(\d{9,12})\b"
)
_STANDALONE_CCCD_RE = re.compile(r"(?<!\d)(0\d{11})(?!\d)")

# Bank account numbers (STK / tài khoản / card 10-19 digits, optionally grouped by spaces/hyphens)
_TAGGED_BANK_RE = re.compile(
    r"(?i)\b(stk|số\s*tài\s*khoản|tai\s*khoan|account(?:\s*no|\s*number)?|iban|card)\s*[:=#\-]?\s*([A-Z]{0,2}\d[\d\s\-]{7,20}\d)\b"
)
_CARD_16_RE = re.compile(r"(?<!\d)(\d{4}[\s\-]?\d{4}[\s\-]?\d{4}[\s\-]?\d{4})(?!\d)")

# Email masking (keep first 2 chars + domain)
_EMAIL_RE = re.compile(r"\b([a-zA-Z0-9._%+\-]{1,64})@([a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})\b")


def _mask_digits(raw: str, keep_tail: int = 3, label: str = "PII") -> str:
    digits = re.sub(r"\D", "", raw)
    if len(digits) <= keep_tail:
        return f"[{label}:****]"
    return f"[{label}:****{digits[-keep_tail:]}]"


def mask_text(text: str | None) -> str:
    """Returns text with Vietnamese phone numbers, CCCD/CMND, bank accounts, and emails masked."""
    if not text:
        return ""
    out = str(text)

    # 1. Tagged bank accounts & 16-digit cards first (longer digit sequences)
    out = _TAGGED_BANK_RE.sub(
        lambda m: f"{m.group(1)}: {_mask_digits(m.group(2), keep_tail=4, label='BANK')}",
        out,
    )
    out = _CARD_16_RE.sub(lambda m: _mask_digits(m.group(1), keep_tail=4, label="CARD"), out)

    # 2. Tagged CCCD/CMND & standalone 12-digit CCCD
    out = _TAGGED_ID_RE.sub(
        lambda m: f"{m.group(1)}: {_mask_digits(m.group(2), keep_tail=3, label='CCCD')}",
        out,
    )
    out = _STANDALONE_CCCD_RE.sub(lambda m: _mask_digits(m.group(1), keep_tail=3, label="CCCD"), out)

    # 3. Vietnamese phone numbers
    out = _VN_PHONE_RE.sub(lambda m: _mask_digits(m.group(0), keep_tail=3, label="PHONE"), out)

    # 4. Emails
    def _mask_email(m: re.Match[str]) -> str:
        local = m.group(1)
        domain = m.group(2)
        prefix = local[:2] if len(local) > 2 else local[:1]
        return f"{prefix}***@{domain}"

    out = _EMAIL_RE.sub(_mask_email, out)
    return out


def mask_payload(obj: Any) -> Any:
    """Recursively masks PII across dicts, lists, tuples, and strings."""
    if isinstance(obj, str):
        return mask_text(obj)
    if isinstance(obj, dict):
        return {k: mask_payload(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [mask_payload(v) for v in obj]
    if isinstance(obj, tuple):
        return tuple(mask_payload(v) for v in obj)
    return obj
