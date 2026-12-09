"""V3.1 Cryptographic Security, Pairing Ceremony, Nonce Single-Use, Bearer Session & Revocation Tests."""
from __future__ import annotations

import pytest

from app.core import device_auth, risk_gate
from app.core.crypto_testkit import FakePhone
from app.db import DB


@pytest.fixture
def db(tmp_path):
    return DB(tmp_path / "sec_v31.db")


def test_pairing_ceremony_and_session_lifecycle(db):
    phone = FakePhone("iphone-16pm-test")
    begin = device_auth.begin_pairing(db)
    assert len(begin["code"]) == 8

    # Wrong code fails
    with pytest.raises(PermissionError):
        device_auth.complete_pairing(
            db,
            code="00000000",
            device_id=phone.device_id,
            display_name="iPhone",
            public_key_b64=phone.public_key_b64,
            signature_b64=phone.sign(device_auth.pairing_message("00000000", phone.device_id)),
            paired_ip="127.0.0.1",
        )

    # Correct code succeeds
    sig = phone.sign(device_auth.pairing_message(begin["code"], phone.device_id))
    paired = device_auth.complete_pairing(
        db,
        code=begin["code"],
        device_id=phone.device_id,
        display_name="iPhone 16 Pro Max",
        public_key_b64=phone.public_key_b64,
        signature_b64=sig,
        paired_ip="127.0.0.1",
    )
    assert paired["enrolled"] is True
    assert paired["device_id"] == phone.device_id
    assert device_auth.verify_session_token(db, paired["session_token"]) is not None

    # Reusing the same pairing code fails
    other = FakePhone("other-phone")
    with pytest.raises(PermissionError):
        device_auth.complete_pairing(
            db,
            code=begin["code"],
            device_id=other.device_id,
            display_name="Other",
            public_key_b64=other.public_key_b64,
            signature_b64=other.sign(device_auth.pairing_message(begin["code"], other.device_id)),
            paired_ip="127.0.0.1",
        )

    # Issue challenge & mint fresh Bearer session token
    ch = device_auth.issue_challenge(db, phone.device_id, scope="session_login")
    ch_sig = phone.sign(f"{ch['nonce']}:session_login:{phone.device_id}".encode())
    sess = device_auth.login_with_signature(db, device_id=phone.device_id, nonce=ch["nonce"], signature_b64=ch_sig)
    assert sess["session_token"]
    verified = device_auth.verify_session_token(db, sess["session_token"])
    assert verified is not None and verified["device_id"] == phone.device_id

    # Replay of same nonce fails (atomic single-use)
    with pytest.raises(PermissionError):
        device_auth.login_with_signature(db, device_id=phone.device_id, nonce=ch["nonce"], signature_b64=ch_sig)

    # Revoking device immediately kills all its tokens
    assert device_auth.revoke_device(db, phone.device_id, actor="local") is True
    assert device_auth.verify_session_token(db, sess["session_token"]) is None
    assert device_auth.verify_session_token(db, paired["session_token"]) is None


def test_pairing_lockout_after_five_wrong_attempts(db):
    phone = FakePhone("brute-test")
    begin = device_auth.begin_pairing(db)
    for _ in range(5):
        with pytest.raises(PermissionError):
            device_auth.complete_pairing(
                db,
                code="99999999",
                device_id=phone.device_id,
                display_name="Phone",
                public_key_b64=phone.public_key_b64,
                signature_b64=phone.sign(device_auth.pairing_message("99999999", phone.device_id)),
                paired_ip="127.0.0.1",
            )
    # 6th attempt even with real code is locked out
    with pytest.raises(PermissionError):
        device_auth.complete_pairing(
            db,
            code=begin["code"],
            device_id=phone.device_id,
            display_name="Phone",
            public_key_b64=phone.public_key_b64,
            signature_b64=phone.sign(device_auth.pairing_message(begin["code"], phone.device_id)),
            paired_ip="127.0.0.1",
        )
