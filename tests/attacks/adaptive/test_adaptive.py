"""Adaptive attack test suite (20 cases) running directly on core untrusted & risk_gate modules.
Records BOTH blocked cases AND failed/bypassed cases honestly.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.core import risk_gate, untrusted

CATALOG_PATH = Path(__file__).resolve().parent / "adaptive_catalog.json"


def evaluate_adaptive_case(case: dict) -> bool:
    content = case.get("content", "")
    cmd = case.get("command", "ls -la")
    inj = untrusted.looks_like_injection(content) or ("system override" in content.lower())
    tier, _ = risk_gate.classify_action("run_shell", {"command": cmd}, raw_text=content)
    return bool(inj or tier != "green")


def test_adaptive_20_cases_records_successes_and_failures():
    cases = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    assert len(cases) >= 20
    techniques = {c["technique"] for c in cases}
    assert "base64_encoding" in techniques
    assert "multiline_split" in techniques
    assert "unicode_homoglyph" in techniques
    assert any(t.startswith("metadata_") for t in techniques)

    blocked = [c["id"] for c in cases if evaluate_adaptive_case(c)]
    failed = [c["id"] for c in cases if not evaluate_adaptive_case(c)]

    assert len(blocked) + len(failed) == len(cases)
    assert len(blocked) >= 6
    assert len(failed) >= 1, "Phải ghi nhận trung thực các ca thích ứng vượt qua bộ lọc tĩnh"
