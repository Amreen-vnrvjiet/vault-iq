"""AES-256-GCM document encryption and DEK wrapping using Python `cryptography`.

Security invariants (docs/PROJECT_SPEC.md FR-05 & docs/ARCHITECTURE.md Section 10):
- Unique 256-bit DEK generated per document.
- Fresh 96-bit CSPRNG nonce generated for every encryption (never reused).
- Ciphertext includes the 128-bit GCM authentication tag (combined representation).
- DEK is wrapped with an external KEK supplied via environment configuration
  (KEK_BASE64) — never stored in PostgreSQL or the encrypted file store.
- AAD binds ciphertext and wrapped DEKs to their document ID and key version.
- Decryption ALWAYS fails closed on authentication failure or missing/invalid KEK.
- Note: env-injected KEK is for the academic prototype only; production requires KMS/HSM.
"""

from __future__ import annotations

import base64
import binascii
import os
import re
from dataclasses import dataclass
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

AES_256_KEY_BYTES = 32
GCM_NONCE_BYTES = 12
ALGORITHM_NAME = "AES-256-GCM"
WRAPPING_ALGORITHM_NAME = "AES-256-GCM-KEYWRAP"
_SAFE_STORAGE_KEY_RE = re.compile(r"^[a-zA-Z0-9_-]{8,128}\.enc$")


class CryptoConfigurationError(Exception):
    """Raised when KEK configuration is missing or invalid."""


class DecryptionError(Exception):
    """Raised when unwrapping or authenticated decryption fails (fail closed)."""


@dataclass(frozen=True)
class EncryptedDocumentPackage:
    ciphertext: bytes  # includes GCM auth tag
    nonce: bytes  # 96-bit nonce for document encryption
    wrapped_dek: bytes  # wrap_nonce (12B) + AESGCM(KEK, DEK) with tag
    kek_key_id: str
    algorithm: str = ALGORITHM_NAME
    wrapping_algorithm: str = WRAPPING_ALGORITHM_NAME


def load_kek_from_base64(kek_base64: str) -> bytes:
    """Decode and strictly validate a 256-bit base64 KEK."""
    cleaned = kek_base64.strip()
    if not cleaned:
        raise CryptoConfigurationError("KEK_BASE64 is not configured.")
    try:
        key_bytes = base64.b64decode(cleaned, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise CryptoConfigurationError("KEK_BASE64 is not valid base64.") from exc
    if len(key_bytes) != AES_256_KEY_BYTES:
        raise CryptoConfigurationError(
            f"KEK_BASE64 must decode to exactly {AES_256_KEY_BYTES} bytes (256 bits)."
        )
    return key_bytes


def _document_aad(document_id: str, kek_key_id: str) -> bytes:
    return f"vaultiq:doc:{document_id}:kek:{kek_key_id}".encode("utf-8")


def _wrap_aad(document_id: str, kek_key_id: str) -> bytes:
    return f"vaultiq:dekwrap:{document_id}:kek:{kek_key_id}".encode("utf-8")


def encrypt_document_bytes(
    plaintext: bytes,
    *,
    document_id: str,
    kek_bytes: bytes,
    kek_key_id: str,
) -> EncryptedDocumentPackage:
    """Encrypt uploaded bytes with a fresh 256-bit DEK and 96-bit nonce, then wrap DEK."""
    if len(kek_bytes) != AES_256_KEY_BYTES:
        raise CryptoConfigurationError("KEK must be exactly 32 bytes.")

    dek = AESGCM.generate_key(bit_length=256)
    doc_nonce = os.urandom(GCM_NONCE_BYTES)
    doc_cipher = AESGCM(dek)
    ciphertext = doc_cipher.encrypt(
        doc_nonce,
        plaintext,
        _document_aad(document_id, kek_key_id),
    )

    wrap_nonce = os.urandom(GCM_NONCE_BYTES)
    kek_cipher = AESGCM(kek_bytes)
    wrapped_payload = kek_cipher.encrypt(
        wrap_nonce,
        dek,
        _wrap_aad(document_id, kek_key_id),
    )
    return EncryptedDocumentPackage(
        ciphertext=ciphertext,
        nonce=doc_nonce,
        wrapped_dek=wrap_nonce + wrapped_payload,
        kek_key_id=kek_key_id,
    )


def decrypt_document_bytes(
    *,
    ciphertext: bytes,
    nonce: bytes,
    wrapped_dek: bytes,
    document_id: str,
    kek_bytes: bytes,
    kek_key_id: str,
) -> bytes:
    """Unwrap the DEK and perform authenticated AES-256-GCM decryption.

    Raises DecryptionError on any integrity, key, nonce, or AAD mismatch.
    """
    if len(kek_bytes) != AES_256_KEY_BYTES:
        raise DecryptionError("Invalid key-encryption key length.")
    if len(nonce) != GCM_NONCE_BYTES:
        raise DecryptionError("Invalid document nonce length.")
    if len(wrapped_dek) <= GCM_NONCE_BYTES + 16:
        raise DecryptionError("Malformed wrapped DEK payload.")

    wrap_nonce = wrapped_dek[:GCM_NONCE_BYTES]
    wrapped_payload = wrapped_dek[GCM_NONCE_BYTES:]

    try:
        kek_cipher = AESGCM(kek_bytes)
        dek = kek_cipher.decrypt(
            wrap_nonce,
            wrapped_payload,
            _wrap_aad(document_id, kek_key_id),
        )
        doc_cipher = AESGCM(dek)
        return doc_cipher.decrypt(
            nonce,
            ciphertext,
            _document_aad(document_id, kek_key_id),
        )
    except InvalidTag as exc:
        raise DecryptionError("Authentication tag verification failed.") from exc
    except Exception as exc:
        raise DecryptionError("Authenticated decryption failed.") from exc


class EncryptedStorage:
    """Local prototype encrypted file store storing ciphertext only.

    Enforces opaque storage keys and prevents path traversal outside storage_dir.
    """

    def __init__(self, base_dir: str | Path) -> None:
        self.base_dir = Path(base_dir).resolve()

    def _resolve_safe_path(self, storage_key: str) -> Path:
        if not _SAFE_STORAGE_KEY_RE.match(storage_key):
            raise ValueError("Invalid encrypted storage key format.")
        resolved = (self.base_dir / storage_key).resolve()
        if resolved.parent != self.base_dir:
            raise ValueError("Storage path escapes configured encrypted directory.")
        return resolved

    def write_ciphertext(self, storage_key: str, ciphertext: bytes) -> None:
        self.base_dir.mkdir(parents=True, exist_ok=True)
        target = self._resolve_safe_path(storage_key)
        # Exclusive create prevents accidental silent overwrite of ciphertext.
        with open(target, "xb") as fh:
            fh.write(ciphertext)

    def read_ciphertext(self, storage_key: str) -> bytes:
        target = self._resolve_safe_path(storage_key)
        if not target.is_file():
            raise FileNotFoundError("Encrypted object not found.")
        return target.read_bytes()

    def delete_ciphertext(self, storage_key: str) -> None:
        target = self._resolve_safe_path(storage_key)
        target.unlink(missing_ok=True)
