from __future__ import annotations

import hashlib
import json
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class PIIVault:
    """Encrypted storage for PII profiles using AES-256-GCM."""

    def __init__(self, encryption_key: bytes):
        if len(encryption_key) != 32:
            raise ValueError("Encryption key must be 32 bytes (256-bit)")
        self._aesgcm = AESGCM(encryption_key)

    @classmethod
    def from_hex(cls, hex_key: str) -> PIIVault:
        """Create a vault from a 64-character hex string."""
        key_bytes = bytes.fromhex(hex_key)
        return cls(key_bytes)

    def encrypt(self, profile_data: dict) -> tuple[bytes, bytes, bytes]:
        """Encrypt profile data. Returns (ciphertext, iv, tag)."""
        plaintext = json.dumps(profile_data, ensure_ascii=False, sort_keys=True).encode("utf-8")
        iv = os.urandom(12)  # 96-bit nonce for AES-GCM
        ciphertext_with_tag = self._aesgcm.encrypt(iv, plaintext, None)
        # AESGCM appends a 16-byte tag
        ct = ciphertext_with_tag[:-16]
        tag = ciphertext_with_tag[-16:]
        return ct, iv, tag

    def decrypt(self, ciphertext: bytes, iv: bytes, tag: bytes) -> dict:
        """Decrypt and return PII profile dict."""
        combined = ciphertext + tag
        plaintext = self._aesgcm.decrypt(iv, combined, None)
        return json.loads(plaintext.decode("utf-8"))

    @staticmethod
    def data_hash(profile_data: dict) -> str:
        """SHA-256 hash for change detection without decryption."""
        canonical = json.dumps(profile_data, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def profile_template_view(profile_data: dict) -> dict:
    """Flatten a decrypted profile into the fields broker plans reference.

    Plans template against `{{profile.first_name}}` and friends so that run
    params only ever carry a profile_id. Keeping this derivation in one place
    means PII is reconstructed at execution time and never persisted with the
    run.
    """
    full_name = str(profile_data.get("full_name") or "").strip()
    parts = full_name.split()
    first_name = parts[0] if parts else ""
    last_name = parts[-1] if len(parts) > 1 else ""

    addresses = profile_data.get("addresses") or []
    current = next(
        (a for a in addresses if isinstance(a, dict) and a.get("current")),
        addresses[0] if addresses and isinstance(addresses[0], dict) else {},
    )

    emails = profile_data.get("email_addresses") or []

    return {
        "full_name": full_name,
        "first_name": first_name,
        "last_name": last_name,
        "city": str(current.get("city") or ""),
        "state": str(current.get("state") or ""),
        "street": str(current.get("street") or ""),
        "zip": str(current.get("zip") or current.get("postal_code") or ""),
        "date_of_birth": str(profile_data.get("date_of_birth") or ""),
        "email": str(emails[0]) if emails else "",
    }
