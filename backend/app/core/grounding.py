"""Value-based numeric grounding: every checkable number in an answer must exist by numeric value in evidence."""
from __future__ import annotations

import math
import re

_UNITS = {
    "%": ("pct", 1.0),
    "$": ("usd", 1.0),
    "usd": ("usd", 1.0),
    "triệu": ("vnd", 1e6),
    "tỷ": ("vnd", 1e9),
    "nghìn": ("vnd", 1e3),
    "ngàn": ("vnd", 1e3),
    "vnd": ("vnd", 1.0),
    "đồng": ("vnd", 1.0),
    "đ": ("vnd", 1.0),
    "gb": ("gb", 1.0),
    "tb": ("tb", 1.0),
    "mb": ("mb", 1.0),
    "ghz": ("ghz", 1.0),
    "mhz": ("mhz", 1.0),
    "°c": ("c", 1.0),
    "k": ("", 1e3),
}
_NUM = re.compile(
    r"(?<![\w.,])(\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)"
    r"(?:\s*(%|\$|triệu|tỷ|nghìn|ngàn|usd|vnd|đồng|đ|gb|tb|mb|ghz|mhz|°c|k)(?!\w))?(?!\w)",
    re.IGNORECASE,
)
_GROUPED = re.compile(r"^\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?$")


def _values(raw: str) -> list[float]:
    s = raw.strip()
    if _GROUPED.match(s):
        seps = [c for c in s if c in ".,"]
        if "." in s and "," in s:
            dec = s[max(s.rfind("."), s.rfind(","))]
            thou = "," if dec == "." else "."
            return [float(s.replace(thou, "").replace(dec, "."))]
        sep = seps[0]
        if len(seps) > 1:
            return [float(s.replace(sep, ""))]
        a, b = s.split(sep)
        return sorted({float(a + b), float(a + "." + b)})
    return [float(s.replace(",", "."))]


def extract_numbers(text: str) -> list[dict]:
    out = []
    for m in _NUM.finditer(text or ""):
        raw, unit_raw = m.group(1), (m.group(2) or "").lower()
        try:
            vals = _values(raw)
        except ValueError:
            continue
        ucls, scale = _UNITS.get(unit_raw, ("", 1.0))
        digits = re.sub(r"\D", "", raw.split(",")[0].split(".")[0]) if not _GROUPED.match(raw) else re.sub(r"\D", "", raw)
        out.append({
            "text": m.group(0).strip(),
            "values": [v * scale for v in vals],
            "unit": ucls,
            "checkable": bool(unit_raw) or len(digits) >= 3 or ("." in raw or "," in raw),
        })
    return out


def _close(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)


def check_numeric_grounding(answer: str, evidence: str) -> tuple[bool, list[str]]:
    if not answer or not evidence:
        return True, []
    ev = extract_numbers(evidence)
    bad: list[str] = []
    for a in extract_numbers(answer):
        if not a["checkable"]:
            continue
        ok = any(
            _close(va, ve) and (not a["unit"] or not e["unit"] or a["unit"] == e["unit"])
            for e in ev
            for va in a["values"]
            for ve in e["values"]
        )
        if not ok:
            bad.append(a["text"])
    return (not bad), bad
