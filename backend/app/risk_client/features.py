"""Privacy-minimized Risk API v2.0 history and context builders.

Enforces docs/API_CONTRACT.md Sections 2.2-2.4:
- Uses ONLY pseudonymous identifiers and activity/session metadata.
- Never reads document contents, emails, passwords, tokens, or encryption keys.
- All emitted timestamps are UTC; calendar day boundaries and working hours are
  evaluated in Asia/Kolkata (IST, UTC+05:30).
- Maps fresh logins (`auth_login`) to `LOGIN_SUCCESS`, explicit logouts to
  `LOGOUT`, and expired sessions to `SESSION_EXPIRED` (at original `expires_at`).
- Sends `null` whenever a history window or context signal is unavailable,
  incomplete, or exceeds MAX_HISTORY_EVENTS_PER_WINDOW.
"""

from __future__ import annotations

import uuid
from datetime import datetime, time, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import ActivityLog, AuditLog, Document, SensitivityLevel, UserSession
from app.risk_client.schemas import (
    MAX_HISTORY_EVENTS_PER_WINDOW,
    HistoryEventV2,
    HistoryWindowV2,
    RequestContextV2,
    RiskHistoryV2,
)

IST = ZoneInfo("Asia/Kolkata")
WORKDAY_START_IST = time(7, 30, 0)
WORKDAY_END_IST = time(17, 30, 0)

_EVENT_TYPE_MAP: dict[str, str] = {
    "auth_login": "LOGIN_SUCCESS",
    "auth_logout": "LOGOUT",
    "session_expired": "SESSION_EXPIRED",
    "document_read_request": "document_read_request",
    "document_download_request": "document_download_request",
}
_TERMINAL_EVENTS = {"LOGOUT", "SESSION_EXPIRED"}
_DOC_ACCESS_EVENTS = {"document_read_request", "document_download_request"}


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _session_ref(session_id: uuid.UUID) -> str:
    return f"sess_{session_id.hex[:12]}"


def is_after_hours_ist(dt_utc: datetime) -> bool:
    """Return True for IST weekends or outside Mon-Fri 07:30:00-17:30:00 IST inclusive."""
    local = _as_utc(dt_utc).astimezone(IST)
    if local.weekday() >= 5:
        return True
    t = local.timetz().replace(tzinfo=None)
    return not (WORKDAY_START_IST <= t <= WORKDAY_END_IST)


def previous_ist_day_bounds_utc(event_time_utc: datetime) -> tuple[datetime, datetime]:
    """Exact previous completed Asia/Kolkata calendar day [start, end) in UTC."""
    local = _as_utc(event_time_utc).astimezone(IST)
    today_start_ist = local.replace(hour=0, minute=0, second=0, microsecond=0)
    prev_start_ist = today_start_ist - timedelta(days=1)
    return prev_start_ist.astimezone(timezone.utc), today_start_ist.astimezone(timezone.utc)


def _session_terminal(session: UserSession, event_time_utc: datetime) -> tuple[str, datetime, str] | None:
    """Return (event_type, terminal_time_utc, reason_code) if completed by event_time_utc."""
    expires_utc = _as_utc(session.expires_at)
    if session.revoked_at is not None:
        revoked_utc = _as_utc(session.revoked_at)
        if revoked_utc <= expires_utc and revoked_utc <= event_time_utc:
            return ("LOGOUT", revoked_utc, "SESSION_ENDED")
        if expires_utc <= event_time_utc:
            return ("SESSION_EXPIRED", expires_utc, "SESSION_EXPIRED")
        return None
    if expires_utc <= event_time_utc:
        return ("SESSION_EXPIRED", expires_utc, "SESSION_EXPIRED")
    return None


def _to_history_event(log: ActivityLog) -> HistoryEventV2 | None:
    mapped_type = _EVENT_TYPE_MAP.get(log.event_type)
    if mapped_type is None or not log.session_id:
        return None
    operation: Literal["read", "download"] | None = None
    if log.operation in ("read", "download"):
        operation = log.operation  # type: ignore[assignment]
    return HistoryEventV2(
        event_id=f"evt_{log.id.hex[:16]}",
        event_type=mapped_type,  # type: ignore[arg-type]
        event_time=_as_utc(log.event_time),
        session_id=log.session_id,
        device_ref=(log.device_ref or "dev_unknown")[:64],
        document_id=str(log.document_id) if log.document_id is not None else None,
        operation=operation,
        outcome=(log.outcome or "allowed")[:24],
        reason_code=(log.reason_code or "UNKNOWN")[:80],
    )


def _synthetic_terminal_event(
    session: UserSession,
    terminal_type: str,
    terminal_time: datetime,
    reason_code: str,
) -> HistoryEventV2:
    prefix = "logout" if terminal_type == "LOGOUT" else "exp"
    return HistoryEventV2(
        event_id=f"evt_{prefix}_{session.id.hex[:12]}",
        event_type=terminal_type,  # type: ignore[arg-type]
        event_time=terminal_time,
        session_id=_session_ref(session.id),
        device_ref=(session.device_ref or "dev_unknown")[:64],
        document_id=None,
        operation=None,
        outcome="allowed",
        reason_code=reason_code,
    )


def build_daily_history_v2(
    db: Session,
    *,
    user_id: uuid.UUID,
    event_time: datetime,
) -> HistoryWindowV2 | None:
    """Build exact previous completed IST day window [window_start, window_end)."""
    now_utc = _as_utc(event_time)
    window_start, window_end = previous_ist_day_bounds_utc(now_utc)

    logs = db.scalars(
        select(ActivityLog)
        .where(
            ActivityLog.user_id == user_id,
            ActivityLog.event_time >= window_start,
            ActivityLog.event_time < window_end,
            ActivityLog.event_type.in_(tuple(_EVENT_TYPE_MAP.keys())),
        )
        .order_by(ActivityLog.event_time.asc(), ActivityLog.id.asc())
        .limit(MAX_HISTORY_EVENTS_PER_WINDOW + 1)
    ).all()

    if len(logs) > MAX_HISTORY_EVENTS_PER_WINDOW:
        return None

    events: list[HistoryEventV2] = []
    seen_ids: set[str] = set()
    sessions_with_terminal: set[str] = set()
    for log in logs:
        item = _to_history_event(log)
        if item is None or item.event_id in seen_ids:
            continue
        events.append(item)
        seen_ids.add(item.event_id)
        if item.event_type in _TERMINAL_EVENTS:
            sessions_with_terminal.add(item.session_id)

    # Supplement terminal events from UserSession if not already logged in activity_logs.
    sessions = db.scalars(select(UserSession).where(UserSession.user_id == user_id)).all()
    for sess in sessions:
        ref = _session_ref(sess.id)
        if ref in sessions_with_terminal:
            continue
        terminal = _session_terminal(sess, now_utc)
        if terminal is None:
            continue
        term_type, term_time, term_reason = terminal
        if window_start <= term_time < window_end:
            synth = _synthetic_terminal_event(sess, term_type, term_time, term_reason)
            if synth.event_id not in seen_ids:
                events.append(synth)
                seen_ids.add(synth.event_id)
                sessions_with_terminal.add(ref)

    if len(events) > MAX_HISTORY_EVENTS_PER_WINDOW:
        return None

    events.sort(key=lambda e: (e.event_time, e.event_id))
    return HistoryWindowV2(window_start=window_start, window_end=window_end, events=events)


def build_session_history_v2(
    db: Session,
    *,
    user_id: uuid.UUID,
    current_session_ref: str,
    event_time: datetime,
    session_ttl_minutes: int | None = None,
) -> HistoryWindowV2 | None:
    """Build window for the most recently completed prior session (never substitute older LOGOUT)."""
    now_utc = _as_utc(event_time)
    ttl_limit = (
        session_ttl_minutes if session_ttl_minutes is not None else get_settings().session_ttl_minutes
    )

    sessions = db.scalars(select(UserSession).where(UserSession.user_id == user_id)).all()
    completed: list[tuple[datetime, UserSession, str, str]] = []
    for sess in sessions:
        if _session_ref(sess.id) == current_session_ref:
            continue
        terminal = _session_terminal(sess, now_utc)
        if terminal is None:
            continue
        term_type, term_time, term_reason = terminal
        completed.append((term_time, sess, term_type, term_reason))

    if not completed:
        return None

    # Pick strictly the most recently completed session; never substitute an older LOGOUT.
    completed.sort(key=lambda item: (item[0], str(item[1].id)), reverse=True)
    term_time, latest_session, term_type, term_reason = completed[0]
    latest_ref = _session_ref(latest_session.id)
    start_time = _as_utc(latest_session.created_at)

    if term_time <= start_time or term_time > now_utc:
        return None
    if (term_time - start_time).total_seconds() / 60.0 > ttl_limit:
        return None

    logs = db.scalars(
        select(ActivityLog)
        .where(
            ActivityLog.user_id == user_id,
            ActivityLog.session_id == latest_ref,
            ActivityLog.event_type.in_(tuple(_EVENT_TYPE_MAP.keys())),
        )
        .order_by(ActivityLog.event_time.asc(), ActivityLog.id.asc())
        .limit(MAX_HISTORY_EVENTS_PER_WINDOW + 1)
    ).all()

    if len(logs) > MAX_HISTORY_EVENTS_PER_WINDOW:
        return None

    login_events: list[HistoryEventV2] = []
    mid_events: list[HistoryEventV2] = []
    terminal_events: list[HistoryEventV2] = []

    for log in logs:
        item = _to_history_event(log)
        if item is None:
            continue
        if item.event_type == "LOGIN_SUCCESS":
            login_events.append(item)
        elif item.event_type in _TERMINAL_EVENTS:
            terminal_events.append(item)
        elif item.event_type in _DOC_ACCESS_EVENTS:
            mid_events.append(item)

    if len(login_events) != 1:
        return None
    login_evt = login_events[0]

    # Use authoritative recorded terminal event if valid; otherwise synthesize from UserSession.
    if len(terminal_events) == 1:
        term_evt = terminal_events[0]
        if term_evt.event_type != term_type or term_evt.event_time != term_time:
            term_evt = _synthetic_terminal_event(latest_session, term_type, term_time, term_reason)
    elif len(terminal_events) == 0:
        term_evt = _synthetic_terminal_event(latest_session, term_type, term_time, term_reason)
    else:
        return None

    window_start = login_evt.event_time
    window_end = term_evt.event_time
    if window_end <= window_start or window_end > now_utc:
        return None
    if (window_end - window_start).total_seconds() / 60.0 > ttl_limit:
        return None

    # Keep only intermediate events strictly within [window_start, window_end].
    valid_mid = [
        e for e in mid_events if window_start <= e.event_time <= window_end
    ]
    valid_mid.sort(key=lambda e: (e.event_time, e.event_id))

    events = [login_evt, *valid_mid, term_evt]
    if len(events) > MAX_HISTORY_EVENTS_PER_WINDOW:
        return None
    if len({e.event_id for e in events}) != len(events):
        return None

    try:
        return HistoryWindowV2(window_start=window_start, window_end=window_end, events=events)
    except ValidationError:
        return None


def build_risk_history_v2(
    db: Session,
    *,
    user_id: uuid.UUID,
    current_session_ref: str,
    event_time: datetime,
) -> RiskHistoryV2:
    daily = build_daily_history_v2(db, user_id=user_id, event_time=event_time)
    session = build_session_history_v2(
        db,
        user_id=user_id,
        current_session_ref=current_session_ref,
        event_time=event_time,
    )
    try:
        return RiskHistoryV2(daily=daily, session=session)
    except ValidationError:
        return RiskHistoryV2(daily=None, session=None)


def build_risk_context_v2(
    db: Session,
    *,
    user_id: uuid.UUID,
    current_session_ref: str,
    current_device_ref: str,
    attempted_action: Literal["read", "download"],
    event_time: datetime,
    honeyfile_access: bool | None = None,
    current_document_sensitivity: SensitivityLevel | None = None,
    current_event_logged: bool = False,
    current_outcome: str | None = None,
) -> RequestContextV2:
    """Build server-generated contextual signals for P (outside ML inputs).

    The 10-minute counters include the current attempt exactly once whether or
    not its ActivityLog row has already been persisted (`current_event_logged`).
    """
    now_utc = _as_utc(event_time)
    day_ago = now_utc - timedelta(hours=24)
    ten_min_ago = now_utc - timedelta(minutes=10)

    successful_logins_24h = db.scalar(
        select(func.count())
        .select_from(ActivityLog)
        .where(
            ActivityLog.user_id == user_id,
            ActivityLog.event_type == "auth_login",
            ActivityLog.event_time >= day_ago,
            ActivityLog.event_time <= now_utc,
        )
    ) or 0

    failed_logins_24h = db.scalar(
        select(func.count())
        .select_from(AuditLog)
        .where(
            AuditLog.actor_id == user_id,
            AuditLog.action == "auth.login",
            AuditLog.outcome == "denied",
            AuditLog.reason_code == "INVALID_CREDENTIALS",
            AuditLog.timestamp >= day_ago,
            AuditLog.timestamp <= now_utc,
        )
    ) or 0

    download_requests_10m = db.scalar(
        select(func.count())
        .select_from(ActivityLog)
        .where(
            ActivityLog.user_id == user_id,
            ActivityLog.event_type == "document_download_request",
            ActivityLog.event_time >= ten_min_ago,
            ActivityLog.event_time <= now_utc,
        )
    ) or 0

    sensitive_requests_10m = db.scalar(
        select(func.count())
        .select_from(ActivityLog)
        .join(Document, ActivityLog.document_id == Document.id)
        .where(
            ActivityLog.user_id == user_id,
            ActivityLog.event_type.in_(tuple(_DOC_ACCESS_EVENTS)),
            Document.sensitivity.in_((SensitivityLevel.CONFIDENTIAL, SensitivityLevel.RESTRICTED)),
            ActivityLog.event_time >= ten_min_ago,
            ActivityLog.event_time <= now_utc,
        )
    ) or 0

    denied_requests_10m = db.scalar(
        select(func.count())
        .select_from(ActivityLog)
        .where(
            ActivityLog.user_id == user_id,
            ActivityLog.outcome.in_(("denied", "restricted")),
            ActivityLog.event_time >= ten_min_ago,
            ActivityLog.event_time <= now_utc,
        )
    ) or 0

    if not current_event_logged:
        if attempted_action == "download":
            download_requests_10m += 1
        if current_document_sensitivity in (
            SensitivityLevel.CONFIDENTIAL,
            SensitivityLevel.RESTRICTED,
        ):
            sensitive_requests_10m += 1
        if current_outcome in ("denied", "restricted"):
            denied_requests_10m += 1

    prior_sessions = db.scalars(select(UserSession).where(UserSession.user_id == user_id)).all()
    prior_devices = {
        sess.device_ref
        for sess in prior_sessions
        if _session_ref(sess.id) != current_session_ref and sess.device_ref
    }
    new_device: bool | None = (
        None if not prior_devices else current_device_ref not in prior_devices
    )

    return RequestContextV2(
        attempted_action=attempted_action,
        login_attempts_24h=int(successful_logins_24h + failed_logins_24h),
        failed_logins_24h=int(failed_logins_24h),
        download_requests_10m=int(download_requests_10m),
        sensitive_requests_10m=int(sensitive_requests_10m),
        denied_requests_10m=int(denied_requests_10m),
        new_device=new_device,
        after_hours=is_after_hours_ist(now_utc),
        honeyfile_access=honeyfile_access,
    )
