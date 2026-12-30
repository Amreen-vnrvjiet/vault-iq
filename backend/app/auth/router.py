"""Authentication routes: POST /api/v1/auth/login and POST /api/v1/auth/logout."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import record_activity, record_audit
from app.auth.dependencies import AuthenticatedContext, get_auth_context
from app.auth.schemas import LoginRequest, LoginResponse, LogoutResponse
from app.core.config import get_settings
from app.core.errors import VaultIQError, get_request_id
from app.core.security import (
    generate_csrf_token,
    generate_session_token,
    hash_token,
    session_expiry,
    utc_now,
    verify_password,
)
from app.db.models import User, UserSession, UserStatus
from app.db.session import get_db
from app.users.schemas import to_user_profile_response

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> LoginResponse:
    settings = get_settings()
    request_id = get_request_id(request)
    normalized_email = payload.email.strip().lower()
    device_ref = (payload.device_ref or "dev_web").strip()[:64] or "dev_web"

    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not verify_password(payload.password, user.password_hash):
        record_audit(
            db,
            actor_id=user.id if user else None,
            action="auth.login",
            resource_type="session",
            resource_id="anonymous",
            outcome="denied",
            reason_code="INVALID_CREDENTIALS",
            correlation_id=request_id,
        )
        db.commit()
        raise VaultIQError(401, "AUTH_REQUIRED", "Invalid email or password.")

    if user.status == UserStatus.SUSPENDED:
        record_audit(
            db,
            actor_id=user.id,
            action="auth.login",
            resource_type="session",
            resource_id=user.employee_code,
            outcome="denied",
            reason_code="ACCOUNT_SUSPENDED",
            correlation_id=request_id,
        )
        db.commit()
        raise VaultIQError(423, "ACCOUNT_SUSPENDED", "This account is suspended.")

    raw_session_token = generate_session_token()
    csrf_token = generate_csrf_token()
    expires_at = session_expiry(settings.session_ttl_minutes)

    db_session = UserSession(
        user_id=user.id,
        token_hash=hash_token(raw_session_token),
        csrf_token=csrf_token,
        device_ref=device_ref,
        expires_at=expires_at,
    )
    db.add(db_session)
    db.flush()

    record_activity(
        db,
        user_id=user.id,
        session_id=f"sess_{db_session.id.hex[:12]}",
        event_type="auth_login",
        outcome="allowed",
        reason_code="SESSION_ESTABLISHED",
        device_ref=device_ref,
    )
    record_audit(
        db,
        actor_id=user.id,
        action="auth.login",
        resource_type="session",
        resource_id=f"sess_{db_session.id.hex[:12]}",
        outcome="success",
        reason_code="SESSION_ESTABLISHED",
        correlation_id=request_id,
    )
    db.commit()

    max_age = settings.session_ttl_minutes * 60
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_session_token,
        max_age=max_age,
        httponly=True,
        secure=settings.is_cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )
    # Double-submit CSRF cookie: readable by JS on same site to echo via X-CSRF-Token header.
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        max_age=max_age,
        httponly=False,
        secure=settings.is_cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )

    return LoginResponse(user=to_user_profile_response(user))


@router.post("/logout", response_model=LogoutResponse)
def logout(
    request: Request,
    response: Response,
    ctx: AuthenticatedContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> LogoutResponse:
    settings = get_settings()
    request_id = get_request_id(request)

    ctx.session.revoked_at = utc_now()
    session_ref = f"sess_{ctx.session.id.hex[:12]}"
    record_activity(
        db,
        user_id=ctx.user.id,
        session_id=session_ref,
        event_type="auth_logout",
        outcome="allowed",
        reason_code="SESSION_ENDED",
        device_ref=ctx.session.device_ref,
        event_time=ctx.session.revoked_at,
    )
    record_audit(
        db,
        actor_id=ctx.user.id,
        action="auth.logout",
        resource_type="session",
        resource_id=session_ref,
        outcome="success",
        reason_code="SESSION_ENDED",
        correlation_id=request_id,
    )
    db.commit()

    response.delete_cookie(key=settings.session_cookie_name, path="/")
    response.delete_cookie(key=settings.csrf_cookie_name, path="/")
    return LogoutResponse(ok=True)
