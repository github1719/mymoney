"""AES-256-GCM + scrypt authenticated encryption for offline encrypted JSON backups."""

from __future__ import annotations

import base64
import hashlib
import json
import os
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

SCRYPT_N = 2**15
SCRYPT_R = 8
SCRYPT_P = 1
KEY_LEN = 32
SALT_LEN = 16
NONCE_LEN = 12


def _derive_key(password: str, salt: bytes, n: int = SCRYPT_N, r: int = SCRYPT_R, p: int = SCRYPT_P) -> bytes:
    kdf = Scrypt(salt=salt, length=KEY_LEN, n=n, r=r, p=p)
    return kdf.derive(password.encode("utf-8"))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def encrypt_json_payload(payload: dict[str, Any], password: str) -> dict[str, Any]:
    """Encrypt a backup JSON dict using AES-256-GCM with a scrypt-derived key."""
    if not password or len(password) < 6:
        raise ValueError("Encryption password must be at least 6 characters.")
    salt = os.urandom(SALT_LEN)
    nonce = os.urandom(NONCE_LEN)
    key = _derive_key(password, salt)
    plaintext = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, b"mymoney-backup-v1")
    return {
        "format": "mymoney_encrypted_backup",
        "format_version": 1,
        "cipher": "AES-256-GCM",
        "kdf": {"name": "scrypt", "n": SCRYPT_N, "r": SCRYPT_R, "p": SCRYPT_P},
        "salt_b64": base64.b64encode(salt).decode("ascii"),
        "nonce_b64": base64.b64encode(nonce).decode("ascii"),
        "ciphertext_b64": base64.b64encode(ciphertext).decode("ascii"),
    }


def decrypt_json_payload(envelope: dict[str, Any], password: str) -> dict[str, Any]:
    """Decrypt and authenticate an encrypted MyMoney backup envelope."""
    if envelope.get("format") != "mymoney_encrypted_backup":
        raise ValueError("Not a valid encrypted MyMoney backup.")
    if not password:
        raise ValueError("Password is required to decrypt this backup.")
    kdf_cfg = envelope.get("kdf", {})
    salt = base64.b64decode(envelope["salt_b64"])
    nonce = base64.b64decode(envelope["nonce_b64"])
    ciphertext = base64.b64decode(envelope["ciphertext_b64"])
    key = _derive_key(
        password,
        salt,
        n=int(kdf_cfg.get("n", SCRYPT_N)),
        r=int(kdf_cfg.get("r", SCRYPT_R)),
        p=int(kdf_cfg.get("p", SCRYPT_P)),
    )
    try:
        plaintext = AESGCM(key).decrypt(nonce, ciphertext, b"mymoney-backup-v1")
    except InvalidTag as exc:
        raise ValueError("Incorrect backup password or corrupted/tampered backup file.") from exc
    return json.loads(plaintext.decode("utf-8"))
