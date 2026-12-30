"""Server-side authentication, CSRF validation, and RBAC dependencies.

All authorization decisions MUST be enforced here (never solely in the UI).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timezone

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import record_activity
from app.core.config import get_settings
from app.core.errors import VaultIQError
from app.core.security import hash_token, utc_now, verify_csrf_token
from app.db.models import ActivityLog, User, UserRole, UserSession, UserStatus
from app.db.session import get_db

MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@dataclass(frozen=True)
class AuthenticatedContext:
    user: User
    session: UserSession


def _as_utc(dt):
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_auth_context(
    request: Request,
    db: Session = Depends(get_db),
) -> AuthenticatedContext:
    settings = get_settings()
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        raise VaultIQError(401, "AUTH_REQUIRED", "Authentication required.")

    token_digest = hash_token(raw_token)
    session = db.scalar(
        select(UserSession).where(UserSession.token_hash == token_digest)
    )
    if session is None or session.revoked_at is not None:
        raise VaultIQError(401, "AUTH_REQUIRED", "Session is invalid or has been revoked.")

    if _as_utc(session.expires_at) <= utc_now():
        session_ref = f"sess_{session.id.hex[:12]}"
        already_logged = db.scalar(
            select(ActivityLog.id).where(
                ActivityLog.session_id == session_ref,
                ActivityLog.event_type == "session_expired",
            )
        )
        if already_logged is None:
            record_activity(
                db,
                user_id=session.user_id,
                session_id=session_ref,
                event_type="session_expired",
                outcome="allowed",
                reason_code="SESSION_EXPIRED",
                device_ref=session.device_ref,
                event_time=_as_utc(session.expires_at),
            )
            db.commit()
        raise VaultIQError(401, "AUTH_REQUIRED", "Session has expired. Please sign in again.")

    user = session.user
    if user.status == UserStatus.SUSPENDED:
        raise VaultIQError(423, "ACCOUNT_SUSPENDED", "This account is suspended.")

    # Enforce double-submit CSRF verification + server session token match on mutations.
    if request.method.upper() in MUTATING_METHODS:
        csrf_cookie = request.cookies.get(settings.csrf_cookie_name)
        csrf_header = request.headers.get("X-CSRF-Token")
        if not (
            verify_csrf_token(csrf_cookie, csrf_header)
            and verify_csrf_token(session.csrf_token, csrf_header)
        ):
            raise VaultIQError(403, "CSRF_INVALID", "CSRF token validation failed.")

    return AuthenticatedContext(user=user, session=session)


def require_user(
    ctx: AuthenticatedContext = Depends(get_auth_context),
) -> User:
    return ctx.user


def require_admin(
    ctx: AuthenticatedContext = Depends(get_auth_context),
) -> User:
    if ctx.user.role.name != UserRole.ADMIN:
        raise VaultIQError(403, "FORBIDDEN", "Administrator access is required for this action.")
    return ctx.user
