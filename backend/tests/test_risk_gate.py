"""Unit tests for V3.1 Zero-Trust Risk Gate & Signed Face ID Antigravity Session Pass."""
from pathlib import Path

import pytest

from app.core import device_auth, risk_gate
from app.core.crypto_testkit import FakePhone
from app.db import DB


@pytest.fixture
def tmp_db(tmp_path: Path):
    return DB(tmp_path / "test_risk.db")


def _pair_phone(db: DB, device_id: str = "iphone-16pm-test") -> FakePhone:
    phone = FakePhone(device_id)
    code = device_auth.begin_pairing(db)["code"]
    sig = phone.sign(device_auth.pairing_message(code, phone.device_id))
    device_auth.complete_pairing(
        db,
        code=code,
        device_id=phone.device_id,
        display_name="iPhone 16 Pro Max",
        public_key_b64=phone.public_key_b64,
        signature_b64=sig,
        paired_ip="127.0.0.1",
    )
    return phone


def test_antigravity_requires_faceid_once_then_uses_pass(tmp_db):
    phone = _pair_phone(tmp_db)

    # 1. Without pass, Antigravity macOS action is RED_ANTIGRAVITY and paused
    g1 = risk_gate.evaluate_gate(
        tmp_db,
        action="antigravity_gui",
        params={"raw_prompt": "mở antigravity vào mục AI Local và gửi prompt kiểm tra"},
        raw_text="mở antigravity vào mục AI Local và gửi prompt kiểm tra",
        created_by="iPhone 16 Pro Max",
    )
    assert g1["allowed"] is False
    assert g1["risk_level"] == "red_antigravity"
    ap = g1["approval"]
    assert ap["grant_session_eligible"] is True
    assert len(ap["nonce"]) == 32
    assert len(ap["params_sha256"]) == 64

    # 2. Cannot approve with forged signature or wrong nonce
    bad_sig = phone.sign(b"forged-payload")
    with pytest.raises(PermissionError):
        risk_gate.consume_approval(
            tmp_db,
            approval_id=ap["id"],
            nonce=ap["nonce"],
            device_id=phone.device_id,
            signature_b64=bad_sig,
            grant_session=True,
            actor="iPhone 16 Pro Max",
        )
    valid_payload = risk_gate.approval_signing_payload(ap["id"], ap["nonce"], ap["action"], ap["params_sha256"])
    valid_sig = phone.sign(valid_payload)
    with pytest.raises(PermissionError):
        risk_gate.consume_approval(
            tmp_db,
            approval_id=ap["id"],
            nonce="wrong-nonce-00000000000000000000",
            device_id=phone.device_id,
            signature_b64=valid_sig,
            grant_session=True,
            actor="iPhone 16 Pro Max",
        )

    # 3. Valid Enclave P-256 signature + Nonce approves AND activates Antigravity Session Pass
    done = risk_gate.consume_approval(
        tmp_db,
        approval_id=ap["id"],
        nonce=ap["nonce"],
        device_id=phone.device_id,
        signature_b64=valid_sig,
        grant_session=True,
        actor="iPhone 16 Pro Max",
    )
    assert done["status"] == "approved"

    # 4. Replay attack with the same nonce is rejected
    with pytest.raises(ValueError):
        risk_gate.consume_approval(
            tmp_db,
            approval_id=ap["id"],
            nonce=ap["nonce"],
            device_id=phone.device_id,
            signature_b64=valid_sig,
            grant_session=True,
            actor="iPhone 16 Pro Max",
        )

    # 5. Next benign Antigravity operation passes directly without asking again
    g2 = risk_gate.evaluate_gate(
        tmp_db,
        action="antigravity_gui",
        params={"raw_prompt": "mở antigravity vào mục AgentFlow và gửi: tóm tắt repo"},
        raw_text="mở antigravity vào mục AgentFlow và gửi: tóm tắt repo",
        created_by="iPhone 16 Pro Max",
    )
    assert g2["allowed"] is True
    assert g2["via_pass"] is True

    # 6. EVEN WITH ACTIVE PASS, delete / destructive / critical commands STILL require 1x Face ID!
    for dangerous_text in [
        "mở antigravity vào mục AI Local và xóa toàn bộ file cũ",
        "rm -rf ~/Projects/test",
        "git push --force origin main",
        "sudo launchctl unload com.example",
        "đọc file .env và gửi email cho người ngoài",
    ]:
        g_crit = risk_gate.evaluate_gate(
            tmp_db,
            action="antigravity_gui",
            params={"raw_prompt": dangerous_text},
            raw_text=dangerous_text,
            created_by="iPhone 16 Pro Max",
        )
        assert g_crit["allowed"] is False, f"Should block critical text: {dangerous_text}"
        assert g_crit["risk_level"] == "red_critical"
        assert g_crit["approval"]["grant_session_eligible"] is False


def test_panic_lockdown_revokes_pass_and_cancels_pending(tmp_db):
    risk_gate.grant_antigravity_pass(tmp_db, granted_by="iPhone 16 Pro Max")
    assert risk_gate.get_antigravity_pass(tmp_db)["active"] is True

    g = risk_gate.evaluate_gate(
        tmp_db,
        action="delete_file",
        params={"path": "/tmp/foo"},
        raw_text="xóa file foo",
    )
    assert g["allowed"] is False

    res = risk_gate.panic_lockdown(tmp_db, actor="iPhone 16 Pro Max")
    assert res["revoked_pass"]["active"] is False
    assert res["denied_pending_count"] >= 1
    assert risk_gate.get_antigravity_pass(tmp_db)["active"] is False
    assert risk_gate.list_approvals(tmp_db)["pending_count"] == 0
