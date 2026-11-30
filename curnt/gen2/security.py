from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import time
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


SEAL_PREFIX = b"CURNT-G2-SEAL\x00"
PAIR_PREFIX = b"CURNT-G2-PAIR\x00"
PURPOSE_FRAME = b"frame"
PURPOSE_BACKUP = b"standby-backup"
PURPOSE_UPDATE = b"satellite-update"


def new_nonce() -> str:
    return secrets.token_hex(12)


def request_signature(secret: str, method: str, path: str, timestamp: int, nonce: str, body: bytes) -> str:
    digest = hashlib.sha256(body).hexdigest()
    message = "\n".join((method.upper(), path, str(timestamp), nonce, digest)).encode("utf-8")
    return hmac.new(str(secret).encode("utf-8"), message, hashlib.sha256).hexdigest()


def auth_headers(secret: str, method: str, path: str, body: bytes) -> dict[str, str]:
    timestamp = int(time.time())
    nonce = new_nonce()
    return {
        "X-CURNT-Timestamp": str(timestamp),
        "X-CURNT-Nonce": nonce,
        "X-CURNT-Signature": request_signature(secret, method, path, timestamp, nonce, body),
    }


def verify_signature(
    secret: str,
    method: str,
    path: str,
    body: bytes,
    *,
    timestamp: str,
    nonce: str,
    signature: str,
    now: int | None = None,
    tolerance_seconds: int = 120,
) -> bool:
    try:
        stamp = int(timestamp)
    except (TypeError, ValueError):
        return False
    current = int(time.time() if now is None else now)
    if abs(current - stamp) > max(10, int(tolerance_seconds)):
        return False
    expected = request_signature(secret, method, path, stamp, str(nonce), body)
    return bool(nonce) and hmac.compare_digest(expected, str(signature))


def _key(secret: str, purpose: bytes) -> bytes:
    return hashlib.sha256(SEAL_PREFIX + purpose + b"\x00" + str(secret).encode("utf-8")).digest()


def seal(secret: str, purpose: bytes, plaintext: bytes, aad: bytes = b"") -> bytes:
    nonce = os.urandom(12)
    encrypted = AESGCM(_key(secret, purpose)).encrypt(nonce, plaintext, aad)
    return SEAL_PREFIX + nonce + encrypted


def open_sealed(secret: str, purpose: bytes, payload: bytes, aad: bytes = b"") -> bytes:
    if not payload.startswith(SEAL_PREFIX) or len(payload) < len(SEAL_PREFIX) + 12 + 16:
        raise ValueError("Ungültiges Generation-2-Paket.")
    offset = len(SEAL_PREFIX)
    return AESGCM(_key(secret, purpose)).decrypt(payload[offset:offset+12], payload[offset+12:], aad)


def pairing_proof(code: str, cluster_id: str, pairing_nonce: str, device_id: str) -> str:
    message = "\n".join((str(cluster_id), str(pairing_nonce), str(device_id))).encode("utf-8")
    return hmac.new(str(code).encode("utf-8"), message, hashlib.sha256).hexdigest()


def _pairing_key(code: str, nonce: str) -> bytes:
    return hashlib.sha256(PAIR_PREFIX + str(code).encode() + b"\x00" + str(nonce).encode()).digest()


def seal_pairing_secret(code: str, pairing_nonce: str, cluster_id: str, device_id: str, secret: str) -> str:
    nonce = os.urandom(12)
    aad = f"{cluster_id}\n{device_id}".encode("utf-8")
    encrypted = AESGCM(_pairing_key(code, pairing_nonce)).encrypt(nonce, str(secret).encode(), aad)
    return base64.b64encode(PAIR_PREFIX + nonce + encrypted).decode("ascii")


def open_pairing_secret(code: str, pairing_nonce: str, cluster_id: str, device_id: str, encoded: str) -> str:
    payload = base64.b64decode(encoded, validate=True)
    if not payload.startswith(PAIR_PREFIX) or len(payload) < len(PAIR_PREFIX) + 12 + 16:
        raise ValueError("Ungültige Pairing-Antwort.")
    offset = len(PAIR_PREFIX)
    aad = f"{cluster_id}\n{device_id}".encode("utf-8")
    plain = AESGCM(_pairing_key(code, pairing_nonce)).decrypt(payload[offset:offset+12], payload[offset+12:], aad)
    return plain.decode("utf-8")


def authority_state_proof(secret: str, cluster_id: str, active_master_id: str, standby_master_id: str, epoch: int) -> str:
    message = "\n".join((str(cluster_id), str(active_master_id), str(standby_master_id), str(int(epoch)))).encode("utf-8")
    return hmac.new(str(secret).encode("utf-8"), b"CURNT-G2-AUTHORITY\x00" + message, hashlib.sha256).hexdigest()
