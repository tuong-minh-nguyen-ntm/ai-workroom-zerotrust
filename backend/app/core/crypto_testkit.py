"""TEST/EVAL ONLY. Software P-256 keys that mimic an iPhone Secure Enclave signer."""
from __future__ import annotations

import base64

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature


class FakePhone:
    def __init__(self, device_id: str = "test-iphone"):
        self.device_id = device_id
        self._k = ec.generate_private_key(ec.SECP256R1())
        nums = self._k.public_key().public_numbers()
        self.public_key_b64 = base64.b64encode(nums.x.to_bytes(32, "big") + nums.y.to_bytes(32, "big")).decode()

    def sign(self, message: bytes) -> str:
        r, s = decode_dss_signature(self._k.sign(message, ec.ECDSA(hashes.SHA256())))
        return base64.b64encode(r.to_bytes(32, "big") + s.to_bytes(32, "big")).decode()
