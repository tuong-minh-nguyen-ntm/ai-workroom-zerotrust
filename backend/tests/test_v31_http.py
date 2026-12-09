"""V3.1 HTTP Security Middleware, Shared Member Chat Preservation & Workstation SSC 2027 Sync Tests."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core import device_auth
from app.core.crypto_testkit import FakePhone
from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_companion_bootstrap_never_leaks_gemini_key(client):
    r = client.get("/api/v1/security/companion-bootstrap")
    assert r.status_code == 200
    body = r.json()
    assert "gemini_api_key" not in body


def test_pairing_and_quarantine_endpoints_over_loopback(client):
    phone = FakePhone("http-test-iphone")
    b = client.post("/api/v1/security/pair/begin")
    assert b.status_code == 200
    code = b.json()["code"]

    p = client.post(
        "/api/v1/security/pair",
        json={
            "pairing_code": code,
            "device_id": phone.device_id,
            "display_name": "Test iPhone 16 Pro Max",
            "public_key_b64": phone.public_key_b64,
            "signature_b64": phone.sign(device_auth.pairing_message(code, phone.device_id)),
        },
    )
    assert p.status_code == 200
    assert p.json()["enrolled"] is True

    ch = client.post(
        "/api/v1/security/session/challenge",
        json={"device_id": phone.device_id},
    )
    assert ch.status_code == 200
    nonce = ch.json()["nonce"]

    sess = client.post(
        "/api/v1/security/session",
        json={
            "device_id": phone.device_id,
            "nonce": nonce,
            "signature_b64": phone.sign(f"{nonce}:session_login:{phone.device_id}".encode()),
        },
    )
    assert sess.status_code == 200
    token = sess.json()["session_token"]
    assert token

    # Verify quarantined memory endpoint works
    q = client.get("/api/v1/memory/quarantine", headers={"Authorization": f"Bearer {token}"})
    assert q.status_code == 200
    assert "items" in q.json()

    # Clean up test device
    rev = client.delete(f"/api/v1/security/devices/{phone.device_id}")
    assert rev.status_code == 200


def test_workstation_sync_includes_swift_student_challenge_2027_reminders(client):
    r = client.get("/api/v1/workstation/sync")
    assert r.status_code == 200
    data = r.json()
    proj_names = [p["name"] for p in data["projects"]]
    assert "Swift Student Challenge 2027" in proj_names

    ssc_tasks = [t for t in data["tasks"] if t.get("tag") == "SSC-2027"]
    assert len(ssc_tasks) == 5
    assert all(t.get("hasReminder") is True for t in ssc_tasks)
    due_dates = {t["dueDate"] for t in ssc_tasks}
    assert "2027-02-08T09:00:00+07:00" in due_dates
    assert "2027-02-18T09:00:00+07:00" in due_dates
    assert "2027-02-25T20:00:00+07:00" in due_dates
    assert "2027-03-01T14:59:00+07:00" in due_dates
    assert "2027-03-31T09:00:00+07:00" in due_dates
