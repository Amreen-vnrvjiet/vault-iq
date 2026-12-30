"""Privacy-minimized behavioural feature aggregator from VaultIQ activity_logs.

IMPORTANT:
- Uses ONLY pseudonymous identifiers and activity event metadata.
- Never reads document contents, emails, passwords, tokens, or encryption keys.
- Feature names are provisional contract placeholders until Member 2 publishes
  feature_schema_v1.json from CERT r5.2 inspection.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ActivityLog
from app.risk_client.schemas import ProvisionalFeatures


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _is_after_hours(dt: datetime) -> bool:
    hour = _as_utc(dt).hour
    return hour < 8 or hour >= 19


def aggregate_provisional_features(
    db: Session,
    *,
    user_id: uuid.UUID,
    session_ref: str,
    session_created_at: datetime,
    current_device_ref: str,
    now: datetime | None = None,
) -> ProvisionalFeatures:
    current_time = _as_utc(now) if now is not None else datetime.now(timezone.utc)
    day_ago = current_time - timedelta(hours=24)
    recent_window = current_time - timedelta(hours=1)

    events = db.scalars(
        select(ActivityLog)
        .where(ActivityLog.user_id == user_id, ActivityLog.event_time >= day_ago)
        .order_by(ActivityLog.event_time.desc())
    ).all()

    daily_login_count = sum(1 for e in events if e.event_type == "auth_login")
    after_hours_count = sum(1 for e in events if _is_after_hours(e.event_time))
    distinct_devices = len({e.device_ref for e in events if e.device_ref} | {current_device_ref})
    recent_downloads = sum(
        1
        for e in events
        if e.operation == "download" and _as_utc(e.event_time) >= recent_window
    )
    failed_attempts = sum(1 for e in events if e.outcome in {"denied", "failed", "restricted"})

    # Check if current_device_ref appeared before the current session.
    prior_devices = {
        e.device_ref for e in events if e.session_id and e.session_id != session_ref
    }
    new_device = bool(prior_devices) and current_device_ref not in prior_devices

    session_minutes = max(
        0,
        int((current_time - _as_utc(session_created_at)).total_seconds() // 60),
    )

    return ProvisionalFeatures(
        daily_login_count=daily_login_count,
        after_hours_activity_count=after_hours_count,
        distinct_devices=distinct_devices,
        recent_download_requests=recent_downloads,
        failed_access_attempts=failed_attempts,
        new_device=new_device,
        session_duration_minutes=session_minutes,
    )
