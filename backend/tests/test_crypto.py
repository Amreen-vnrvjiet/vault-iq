"""Unit and security tests for AES-256-GCM encryption, DEK wrapping, and storage."""

from __future__ import annotations

import base64
import os
from pathlib import Path

import pytest

from app.crypto.service import (
    CryptoConfigurationError,
    DecryptionError,
    EncryptedStorage,
    decrypt_document_bytes,
    encrypt_document_bytes,
    load_kek_from_base64,
)


def _kek() -> bytes:
    return os.urandom(32)


def test_load_kek_validates_strict_256_bit_base64() -> None:
    raw = os.urandom(32)
    encoded = base64.b64encode(raw).decode("ascii")
    assert load_kek_from_base64(encoded) == raw

    with pytest.raises(CryptoConfigurationError):
        load_kek_from_base64("")

    with pytest.raises(CryptoConfigurationError):
        load_kek_from_base64("not-valid-base64!!!")

    with pytest.raises(CryptoConfigurationError):
        load_kek_from_base64(base64.b64encode(os.urandom(16)).decode("ascii"))


def test_roundtrip_and_unique_nonce_and_dek() -> None:
    kek = _kek()
    plaintext = b"Confidential VaultIQ payload 1234567890"

    pkg1 = encrypt_document_bytes(plaintext, document_id="doc-1", kek_bytes=kek, kek_key_id="kek-v1")
    pkg2 = encrypt_document_bytes(plaintext, document_id="doc-1", kek_bytes=kek, kek_key_id="kek-v1")

    assert pkg1.ciphertext != plaintext
    assert pkg1.nonce != pkg2.nonce
    assert pkg1.ciphertext != pkg2.ciphertext
    assert pkg1.wrapped_dek != pkg2.wrapped_dek
    assert len(pkg1.nonce) == 12

    recovered = decrypt_document_bytes(
        ciphertext=pkg1.ciphertext,
        nonce=pkg1.nonce,
        wrapped_dek=pkg1.wrapped_dek,
        document_id="doc-1",
        kek_bytes=kek,
        kek_key_id="kek-v1",
    )
    assert recovered == plaintext


def test_tampered_ciphertext_fails_closed() -> None:
    kek = _kek()
    pkg = encrypt_document_bytes(b"sensitive bytes", document_id="doc-2", kek_bytes=kek, kek_key_id="kek-v1")

    tampered = bytearray(pkg.ciphertext)
    tampered[0] ^= 0xFF

    with pytest.raises(DecryptionError):
        decrypt_document_bytes(
            ciphertext=bytes(tampered),
            nonce=pkg.nonce,
            wrapped_dek=pkg.wrapped_dek,
            document_id="doc-2",
            kek_bytes=kek,
            kek_key_id="kek-v1",
        )


def test_tampered_wrapped_dek_wrong_kek_and_cross_doc_aad_fail_closed() -> None:
    kek = _kek()
    wrong_kek = _kek()
    pkg = encrypt_document_bytes(b"secret", document_id="doc-A", kek_bytes=kek, kek_key_id="kek-v1")

    tampered_wrap = bytearray(pkg.wrapped_dek)
    tampered_wrap[-1] ^= 0x01
    with pytest.raises(DecryptionError):
        decrypt_document_bytes(
            ciphertext=pkg.ciphertext,
            nonce=pkg.nonce,
            wrapped_dek=bytes(tampered_wrap),
            document_id="doc-A",
            kek_bytes=kek,
            kek_key_id="kek-v1",
        )

    with pytest.raises(DecryptionError):
        decrypt_document_bytes(
            ciphertext=pkg.ciphertext,
            nonce=pkg.nonce,
            wrapped_dek=pkg.wrapped_dek,
            document_id="doc-A",
            kek_bytes=wrong_kek,
            kek_key_id="kek-v1",
        )

    # Cross-document transplant must fail AAD verification.
    with pytest.raises(DecryptionError):
        decrypt_document_bytes(
            ciphertext=pkg.ciphertext,
            nonce=pkg.nonce,
            wrapped_dek=pkg.wrapped_dek,
            document_id="doc-B",
            kek_bytes=kek,
            kek_key_id="kek-v1",
        )


def test_encrypted_storage_blocks_path_traversal(tmp_path: Path) -> None:
    storage = EncryptedStorage(tmp_path / "encrypted")
    valid_key = "a1b2c3d4e5f60718.enc"
    storage.write_ciphertext(valid_key, b"cipher")
    assert storage.read_ciphertext(valid_key) == b"cipher"

    for bad_key in ("../escape.enc", "sub/file.enc", "plaintext.pdf", "short.enc"):
        with pytest.raises(ValueError):
            storage.write_ciphertext(bad_key, b"x")
