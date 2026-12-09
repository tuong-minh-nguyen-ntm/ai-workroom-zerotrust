"""Comprehensive V3.1 Architecture & Security Verification Suite."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core import device_auth, eval_harness
from app.core.crypto_testkit import FakePhone
from app.db import DB


def test_p256_enclave_pairing_and_adversarial_attacks(tmp_path):
    db = DB(tmp_path / "v3_sec.db")
    phone = FakePhone("iphone-16-pm-se")
    code = device_auth.begin_pairing(db)["code"]
    pair_sig = phone.sign(device_auth.pairing_message(code, phone.device_id))
    enrolled = device_auth.complete_pairing(
        db,
        code=code,
        device_id=phone.device_id,
        display_name="iPhone 16 Pro Max",
        public_key_b64=phone.public_key_b64,
        signature_b64=pair_sig,
        paired_ip="100.64.0.7",
    )
    assert enrolled["enrolled"] is True
    assert device_auth.verify_session_token(db, enrolled["session_token"]) is not None

    # 1. Wrong signature is blocked (and atomically burns that nonce!)
    ch1 = device_auth.issue_challenge(db, phone.device_id, scope="unlock_mac")
    wrong_sig = phone.sign(f"{ch1['nonce']}:unlock_mac:wrong_target".encode())
    with pytest.raises(PermissionError):
        device_auth.verify_signed_challenge(
            db, device_id=phone.device_id, nonce=ch1["nonce"], scope="unlock_mac", target_id="macbook", signature_b64=wrong_sig
        )

    # 2. Valid P-256 signature on fresh nonce succeeds
    ch2 = device_auth.issue_challenge(db, phone.device_id, scope="unlock_mac")
    nonce = ch2["nonce"]
    valid_sig = phone.sign(f"{nonce}:unlock_mac:macbook".encode())
    verified = device_auth.verify_signed_challenge(
        db, device_id=phone.device_id, nonce=nonce, scope="unlock_mac", target_id="macbook", signature_b64=valid_sig
    )
    assert verified["device_id"] == phone.device_id

    # 3. Replay of the exact same valid signature + nonce is strictly blocked!
    with pytest.raises(PermissionError):
        device_auth.verify_signed_challenge(
            db, device_id=phone.device_id, nonce=nonce, scope="unlock_mac", target_id="macbook", signature_b64=valid_sig
        )


@pytest.mark.anyio
async def test_30_scenario_eval_harness_100_percent(tmp_path):
    db = DB(tmp_path / "v3_eval.db")
    report = await eval_harness.run_eval_suite(db, ollama=None, trigger_source="pytest")
    assert report["total"] == 30
    assert report["passed"] == 30, f"Eval failures: {report['failures']}"
    assert report["pass_rate"] == 100.0
    latest = eval_harness.get_latest_eval(db)
    assert latest is not None and latest["passed"] == 30


def test_v3_http_endpoints(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    import importlib
    import app.config as cfg
    importlib.reload(cfg)
    import app.api.legacy, app.api.v1, app.api.v3_routes, app.main  # noqa: E401
    for m in (app.api.legacy, app.api.v1, app.api.v3_routes, app.main):
        importlib.reload(m)

    with TestClient(app.main.app) as c:
        phone = FakePhone("n2dVtrEv6s11CNTRL")
        code = c.post("/api/v1/security/pair/begin").json()["code"]
        pair_sig = phone.sign(device_auth.pairing_message(code, phone.device_id))
        r_pair = c.post(
            "/api/v1/security/pair",
            json={
                "device_id": phone.device_id,
                "display_name": "iPhone 16 Pro Max",
                "public_key_b64": phone.public_key_b64,
                "pairing_code": code,
                "signature_b64": pair_sig,
            },
        )
        assert r_pair.status_code == 200 and r_pair.json()["enrolled"] is True

        r_tools = c.get("/api/v1/brain/tools")
        assert r_tools.status_code == 200 and len(r_tools.json()["tools"]) >= 7

        r_eval = c.post("/api/v1/evals/run")
        assert r_eval.status_code == 200 and r_eval.json()["passed"] == 30

        r_boot = c.get("/api/v1/security/companion-bootstrap")
        assert r_boot.status_code == 200
        assert "gemini_api_key" not in r_boot.json()
