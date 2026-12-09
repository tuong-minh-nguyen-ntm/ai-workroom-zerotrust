"""V3.1 Device identity: P-256 verification via `cryptography`, one-time 8-digit pairing codes,
atomic single-use nonces, and bearer session tokens bound to an enrolled device.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

CHALLENGE_TTL_SECONDS = 90.0
SESSION_TOKEN_TTL_SECONDS = 30 * 24 * 3600.0
PAIRING_CODE_TTL_SECONDS = 120.0
PAIRING_MAX_ATTEMPTS = 5
_DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9._:\-]{3,120}$")

AUTH_SCHEMA = """
CREATE TABLE IF NOT EXISTS enrolled_devices (
  device_id TEXT PRIMARY KEY,
  display_name TEXT NOT NULL,
  public_key_b64 TEXT NOT NULL,
  tailnet_zone TEXT NOT NULL DEFAULT 'admin_private',
  paired_ip TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL,
  last_used_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_challenges (
  nonce TEXT PRIMARY KEY,
  device_id TEXT NOT NULL,
  scope TEXT NOT NULL,
  created_at REAL NOT NULL,
  expires_at REAL NOT NULL,
  used_at REAL
);
CREATE INDEX IF NOT EXISTS idx_auth_challenges_exp ON auth_challenges(expires_at);
CREATE TABLE IF NOT EXISTS device_tokens (
  token_hash TEXT PRIMARY KEY,
  device_id TEXT NOT NULL,
  display_name TEXT NOT NULL,
  created_at REAL NOT NULL,
  expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS pairing_codes (
  code_hash TEXT PRIMARY KEY,
  created_at REAL NOT NULL,
  expires_at REAL NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  used_at REAL
);
"""


def _b64_decode(val: str) -> bytes:
    s = (val or "").strip().replace("-", "+").replace("_", "/")
    s += "=" * (-len(s) % 4)
    return base64.b64decode(s)


def _b64_encode(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def parse_p256_public_key(pub_b64: str) -> ec.EllipticCurvePublicKey:
    """Accepts CryptoKit rawRepresentation (64 B x||y), ANSI x9.63 (65 B, 0x04||x||y) or DER SPKI."""
    try:
        raw = _b64_decode(pub_b64)
    except Exception as e:  # noqa: BLE001
        raise ValueError("public key is not valid base64") from e
    try:
        if len(raw) == 64:
            raw = b"\x04" + raw
        if len(raw) == 65 and raw[0] == 4:
            return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)
        key = serialization.load_der_public_key(raw)
        if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
            raise ValueError("not a P-256 key")
        return key
    except ValueError:
        raise
    except Exception as e:  # noqa: BLE001
        raise ValueError("invalid P-256 public key") from e


def public_key_fingerprint(pub_b64: str) -> str:
    key = parse_p256_public_key(pub_b64)
    pt = key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return hashlib.sha256(pt).hexdigest()[:16]


def verify_p256_sha256(pub_b64: str, message: bytes, sig_b64: str) -> bool:
    """CryptoKit signatures are raw r||s (64 B); DER is accepted too."""
    try:
        key = parse_p256_public_key(pub_b64)
        sig = _b64_decode(sig_b64)
        if len(sig) == 64:
            sig = encode_dss_signature(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big"))
        key.verify(sig, message, ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False
    except Exception:  # noqa: BLE001
        return False


def ensure_tables(db) -> None:
    with db.connect() as c:
        c.executescript(AUTH_SCHEMA)


def _prune_expired(db) -> None:
    now_ts = time.time()
    db.execute("DELETE FROM auth_challenges WHERE expires_at < ?", (now_ts - 300,))
    db.execute("DELETE FROM device_tokens WHERE expires_at < ?", (now_ts,))
    db.execute("DELETE FROM pairing_codes WHERE expires_at < ?", (now_ts - 300,))


def get_enrolled_device(db, device_id: str) -> dict | None:
    ensure_tables(db)
    rows = db.query("SELECT * FROM enrolled_devices WHERE device_id=?", ((device_id or "").strip(),))
    return rows[0] if rows else None


def list_enrolled_devices(db) -> list[dict]:
    ensure_tables(db)
    rows = db.query(
        "SELECT device_id, display_name, tailnet_zone, paired_ip, created_at, last_used_at, public_key_b64 "
        "FROM enrolled_devices ORDER BY created_at"
    )
    for r in rows:
        try:
            r["key_fingerprint"] = public_key_fingerprint(r.pop("public_key_b64"))
        except ValueError:
            r["key_fingerprint"] = "invalid"
    return rows


def revoke_device(db, device_id: str, actor: str) -> bool:
    ensure_tables(db)
    did = (device_id or "").strip()
    n = db.execute("DELETE FROM enrolled_devices WHERE device_id=?", (did,))
    db.execute("DELETE FROM device_tokens WHERE device_id=?", (did,))
    db.execute("DELETE FROM auth_challenges WHERE device_id=?", (did,))
    db.audit(actor, "security.device_revoked", did, "")
    return bool(n)


def begin_pairing(db) -> dict:
    """Mac-side only (loopback). Returns an 8-digit code displayed on the Mac."""
    ensure_tables(db)
    _prune_expired(db)
    db.execute("DELETE FROM pairing_codes")
    code = f"{secrets.randbelow(10**8):08d}"
    now_ts = time.time()
    db.execute(
        "INSERT INTO pairing_codes(code_hash, created_at, expires_at, attempts, used_at) VALUES (?,?,?,0,NULL)",
        (hashlib.sha256(code.encode()).hexdigest(), now_ts, now_ts + PAIRING_CODE_TTL_SECONDS),
    )
    db.audit("local", "security.pairing_started", "", f"ttl={int(PAIRING_CODE_TTL_SECONDS)}s")
    return {"code": code, "expires_in": int(PAIRING_CODE_TTL_SECONDS)}


def pairing_message(code: str, device_id: str) -> bytes:
    return f"pair:{code}:{device_id}".encode("utf-8")


def complete_pairing(
    db, *, code: str, device_id: str, display_name: str, public_key_b64: str, signature_b64: str, paired_ip: str
) -> dict:
    ensure_tables(db)
    clean_id = (device_id or "").strip()
    if not _DEVICE_ID_RE.match(clean_id):
        raise ValueError("device_id must be 3-120 chars of [A-Za-z0-9._:-]")
    parse_p256_public_key(public_key_b64)
    now_ts = time.time()
    code = (code or "").strip()

    reserved = db.execute(
        "UPDATE pairing_codes SET attempts = attempts + 1 WHERE used_at IS NULL AND expires_at > ? AND attempts < ?",
        (now_ts, PAIRING_MAX_ATTEMPTS),
    )
    if reserved != 1:
        db.audit("remote", "security.pairing_refused", clean_id, f"ip={paired_ip} reason=no_live_code")
        raise PermissionError("No live pairing session. Start pairing on the Mac first.")
    code_hash = hashlib.sha256(code.encode()).hexdigest()
    row = db.query("SELECT * FROM pairing_codes WHERE used_at IS NULL")
    if not row or not hmac.compare_digest(row[0]["code_hash"], code_hash):
        db.audit("remote", "security.pairing_bad_code", clean_id, f"ip={paired_ip}")
        raise PermissionError("Wrong pairing code.")

    if not verify_p256_sha256(public_key_b64, pairing_message(code, clean_id), signature_b64):
        db.execute("UPDATE pairing_codes SET used_at=? WHERE code_hash=?", (now_ts, code_hash))
        raise PermissionError("Proof-of-possession signature invalid.")

    if db.execute("UPDATE pairing_codes SET used_at=? WHERE code_hash=? AND used_at IS NULL", (now_ts, code_hash)) != 1:
        raise PermissionError("Pairing code already used.")
    if get_enrolled_device(db, clean_id):
        raise ValueError("Device already enrolled. Revoke it on the Mac before pairing again.")
    name = (display_name or clean_id)[:120]
    db.execute(
        "INSERT INTO enrolled_devices(device_id, display_name, public_key_b64, tailnet_zone, paired_ip, created_at, last_used_at)"
        " VALUES (?,?,?,?,?,?,?)",
        (clean_id, name, public_key_b64.strip(), "admin_private", paired_ip, now_ts, now_ts),
    )
    db.audit(name, "security.device_enrolled", clean_id, f"ip={paired_ip} fp={public_key_fingerprint(public_key_b64)}")
    return {
        "enrolled": True,
        "device_id": clean_id,
        "key_fingerprint": public_key_fingerprint(public_key_b64),
        **issue_session_token(db, clean_id),
    }


def issue_challenge(db, device_id: str, scope: str = "red_action") -> dict:
    ensure_tables(db)
    _prune_expired(db)
    did = (device_id or "").strip()
    if not get_enrolled_device(db, did):
        raise PermissionError("Device is not enrolled.")
    now_ts = time.time()
    nonce = secrets.token_urlsafe(24)
    exp = now_ts + CHALLENGE_TTL_SECONDS
    db.execute(
        "INSERT INTO auth_challenges(nonce, device_id, scope, created_at, expires_at, used_at) VALUES (?,?,?,?,?,NULL)",
        (nonce, did, scope[:60], now_ts, exp),
    )
    return {"nonce": nonce, "device_id": did, "scope": scope, "expires_at": exp, "ttl_seconds": int(CHALLENGE_TTL_SECONDS)}


def verify_signed_challenge(db, *, device_id: str, nonce: str, scope: str, target_id: str, signature_b64: str) -> dict:
    """Atomically consume the nonce before verifying the signature over `nonce:scope:target_id`."""
    ensure_tables(db)
    did = (device_id or "").strip()
    dev = get_enrolled_device(db, did)
    if not dev:
        raise PermissionError("Device is not enrolled.")
    now_ts = time.time()
    n = db.execute(
        "UPDATE auth_challenges SET used_at=? WHERE nonce=? AND device_id=? AND scope=? AND used_at IS NULL AND expires_at>?",
        (now_ts, (nonce or "").strip(), did, scope, now_ts),
    )
    if n != 1:
        db.audit(dev["display_name"], "security.challenge_rejected", target_id, f"scope={scope}")
        try:
            from . import security_telemetry

            security_telemetry.record_crypto_verification(
                status="REPLAY_BLOCKED",
                nonce=str(nonce or ""),
                device_id=did,
                detail=f"403 REPLAY BLOCKED: Challenge nonce không hợp lệ, đã dùng hoặc hết hạn (scope={scope}).",
            )
        except Exception:  # noqa: BLE001
            pass
        raise PermissionError("Challenge unknown, expired, already used, or issued for another device/scope.")
    msg = f"{nonce}:{scope}:{target_id}".encode("utf-8")
    if not verify_p256_sha256(dev["public_key_b64"], msg, signature_b64):
        db.audit(dev["display_name"], "security.signature_invalid", target_id, f"scope={scope}")
        try:
            from . import security_telemetry

            security_telemetry.record_crypto_verification(
                status="INVALID_SIGNATURE",
                nonce=str(nonce or ""),
                device_id=did,
                detail=f"403 INVALID SIGNATURE: Chữ ký ECDSA P-256 giả mạo bị từ chối (scope={scope}).",
            )
        except Exception:  # noqa: BLE001
            pass
        raise PermissionError("Invalid P-256 signature.")
    db.execute("UPDATE enrolled_devices SET last_used_at=? WHERE device_id=?", (now_ts, did))
    db.audit(dev["display_name"], "security.signature_verified", target_id, f"scope={scope}")
    try:
        from . import security_telemetry

        security_telemetry.record_crypto_verification(
            status="VERIFIED",
            nonce=str(nonce or ""),
            device_id=did,
            detail=f"ECDSA P-256 VERIFIED cho thiết bị '{did}' (scope={scope}).",
        )
    except Exception:  # noqa: BLE001
        pass
    return dev


def issue_session_token(db, device_id: str) -> dict:
    dev = get_enrolled_device(db, device_id)
    if not dev:
        raise PermissionError("Device is not enrolled.")
    raw = secrets.token_urlsafe(32)
    now_ts = time.time()
    db.execute(
        "INSERT INTO device_tokens(token_hash, device_id, display_name, created_at, expires_at) VALUES (?,?,?,?,?)",
        (hashlib.sha256(raw.encode()).hexdigest(), dev["device_id"], dev["display_name"], now_ts, now_ts + SESSION_TOKEN_TTL_SECONDS),
    )
    return {"session_token": raw, "session_expires_at": now_ts + SESSION_TOKEN_TTL_SECONDS}


def login_with_signature(db, *, device_id: str, nonce: str, signature_b64: str) -> dict:
    verify_signed_challenge(db, device_id=device_id, nonce=nonce, scope="session_login", target_id=device_id, signature_b64=signature_b64)
    return issue_session_token(db, device_id)


def verify_session_token(db, raw_token: str | None) -> dict | None:
    """Returns the enrolled device behind a valid bearer token, or None."""
    if not raw_token:
        return None
    ensure_tables(db)
    h = hashlib.sha256(raw_token.strip().encode()).hexdigest()
    rows = db.query(
        "SELECT d.device_id, d.display_name, d.tailnet_zone FROM device_tokens t "
        "JOIN enrolled_devices d ON d.device_id = t.device_id WHERE t.token_hash=? AND t.expires_at>?",
        (h, time.time()),
    )
    return rows[0] if rows else None
