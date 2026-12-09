"""V3.1 Value-Based Numeric Grounding Tests."""
from __future__ import annotations

from app.core.grounding import check_numeric_grounding


def test_exact_and_formatted_numbers_grounded():
    ev = "MacBook Pro M4 Pro có 48 GB RAM, giá 49.99 triệu đồng, SSD dùng 52.5%."
    ok, bad = check_numeric_grounding("Máy có 48 GB RAM, giá 49,99 triệu và ổ đĩa 52.5%.", ev)
    assert ok is True
    assert bad == []


def test_substring_hallucination_caught():
    # '10%' MUST NOT match '100%'!
    ev = "Tiến độ hiện tại là 100%."
    ok, bad = check_numeric_grounding("Tiến độ mới chỉ đạt 10%.", ev)
    assert ok is False
    assert any("10" in b for b in bad)


def test_thousands_separator_equivalence():
    ev = "Ngân sách: 1,500 USD cho phần cứng."
    ok, bad = check_numeric_grounding("Chi phí dự kiến là 1500 USD.", ev)
    assert ok is True
    assert bad == []


def test_invented_price_caught():
    ev = "CPU 14%, RAM 61%."
    ok, bad = check_numeric_grounding("Giá hiện tại là 29.9 triệu đồng.", ev)
    assert ok is False
    assert len(bad) == 1
