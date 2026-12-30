"""Password hashing, opaque session tokens, and CSRF token utilities.

Security properties:
- Passwords hashed with Argon2id (never stored or logged in plaintext).
- Session tokens are 256-bit CSPRNG values; only SHA-256 digests are persisted
  in PostgreSQL so a DB read cannot hijack active sessions.
- CSRF tokens verified using constant-time hmac.compare_digest.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()


def hash_password(plain_password: str) -> str:
    return _hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def verify_csrf_token(cookie_token: str | None, header_token: str | None) -> bool:
    if not cookie_token or not header_token:
        return False
    return hmac.compare_digest(cookie_token, header_token)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def session_expiry(ttl_minutes: int) -> datetime:
    return utc_now() + timedelta(minutes=ttl_minutes)
