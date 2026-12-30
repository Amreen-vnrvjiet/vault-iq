"""Append-oriented audit log writer.

Never write passwords, session tokens, CSRF tokens, encryption keys, or
document plaintext to audit_logs or activity_logs.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.db.models import ActivityLog, AuditLog


def record_audit(
    db: Session,
    *,
    actor_id: uuid.UUID | None,
    action: str,
    resource_type: str,
    resource_id: str,
    outcome: str,
    reason_code: str,
    correlation_id: str,
) -> AuditLog:
    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        reason_code=reason_code,
        correlation_id=correlation_id,
    )
    db.add(entry)
    return entry


def record_activity(
    db: Session,
    *,
    user_id: uuid.UUID,
    event_type: str,
    outcome: str,
    reason_code: str,
    device_ref: str = "dev_unknown",
    session_id: str | None = None,
    document_id: uuid.UUID | None = None,
    operation: str | None = None,
    event_time: datetime | None = None,
) -> ActivityLog:
    event = ActivityLog(
        user_id=user_id,
        session_id=session_id,
        event_type=event_type,
        event_time=event_time if event_time is not None else datetime.now(timezone.utc),
        device_ref=device_ref[:64],
        document_id=document_id,
        operation=operation,
        outcome=outcome,
        reason_code=reason_code,
    )
    db.add(event)
    return event
