"""Admin routes for alerts inspection/resolution and audit log search."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.auth.dependencies import require_admin
from app.core.errors import VaultIQError, get_request_id
from app.core.security import utc_now
from app.ws.router import alerts_manager
from app.db.models import (
    ActivityLog,
    AlertStatus,
    AuditLog,
    Document,
    RiskAssessment,
    RiskLevel,
    SecurityAlert,
    User,
)
from app.db.session import get_db

router = APIRouter(prefix="/api/v1/admin", tags=["admin-security"])


class UpdateAlertPayload(BaseModel):
    status: AlertStatus
    resolution_note: str | None = Field(default=None, max_length=2000)


def _serialize_alert(db: Session, alert: SecurityAlert) -> dict:
    user = db.get(User, alert.user_id)
    doc = db.get(Document, alert.document_id) if alert.document_id else None
    ra = db.get(RiskAssessment, alert.risk_assessment_id)
    resolver = db.get(User, alert.resolved_by) if alert.resolved_by else None
    return {
        "id": str(alert.id),
        "user_id": str(alert.user_id),
        "user_display_code": user.employee_code if user else "unknown",
        "department_name": user.department.name if user else "Unknown",
        "document_id": str(alert.document_id) if alert.document_id else None,
        "document_title": doc.title if doc else None,
        "risk_assessment_id": str(alert.risk_assessment_id),
        "severity": alert.severity.value,
        "status": alert.status.value,
        "risk_score": ra.risk_score if ra else 0,
        "model_version": ra.model_version if ra else "unknown",
        "reason_codes": ra.reason_codes if ra else [],
        "resolution_note": alert.resolution_note,
        "created_at": alert.created_at.isoformat(),
        "resolved_by": resolver.name if resolver else None,
        "resolved_at": alert.resolved_at.isoformat() if alert.resolved_at else None,
    }


@router.get("/alerts")
def list_alerts(
    severity: RiskLevel | None = Query(default=None),
    status: AlertStatus | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    filters = []
    if severity is not None:
        filters.append(SecurityAlert.severity == severity)
    if status is not None:
        filters.append(SecurityAlert.status == status)

    total = db.scalar(select(func.count()).select_from(SecurityAlert).where(*filters)) or 0
    rows = db.scalars(
        select(SecurityAlert)
        .where(*filters)
        .order_by(SecurityAlert.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [_serialize_alert(db, a) for a in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/alerts/{alert_id}")
def get_alert_detail(
    alert_id: str,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    try:
        parsed_id = uuid.UUID(alert_id)
    except ValueError as exc:
        raise VaultIQError(400, "INVALID_REQUEST", "Invalid alert identifier.") from exc

    alert = db.get(SecurityAlert, parsed_id)
    if alert is None:
        raise VaultIQError(404, "RESOURCE_NOT_FOUND", "Alert not found.")

    ra = db.get(RiskAssessment, alert.risk_assessment_id)
    user = db.get(User, alert.user_id)
    related_events = db.scalars(
        select(ActivityLog)
        .where(ActivityLog.user_id == alert.user_id)
        .order_by(ActivityLog.event_time.desc())
        .limit(20)
    ).all()

    return {
        "alert": _serialize_alert(db, alert),
        "risk_assessment": (
            {
                "request_id": ra.request_id,
                "user_id": user.employee_code if user else "unknown",
                "model_version": ra.model_version,
                "feature_schema_version": ra.feature_schema_version,
                "daily_anomaly_score": ra.daily_anomaly_score,
                "session_anomaly_score": ra.session_anomaly_score,
                "risk_score": ra.risk_score,
                "risk_level": ra.risk_level.value,
                "recommendation": ra.recommendation,
                "reason_codes": ra.reason_codes,
                "explanation": ra.explanation,
                "assessed_at": ra.assessed_at.isoformat(),
            }
            if ra
            else None
        ),
        "related_events": [
            {
                "id": str(ev.id),
                "event_type": ev.event_type,
                "event_time": ev.event_time.isoformat(),
                "document_id": str(ev.document_id) if ev.document_id else None,
                "document_title": None,
                "operation": ev.operation,
                "outcome": ev.outcome,
                "reason_code": ev.reason_code,
                "device_ref": ev.device_ref,
            }
            for ev in related_events
        ],
    }


@router.patch("/alerts/{alert_id}")
def update_alert(
    alert_id: str,
    payload: UpdateAlertPayload,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    try:
        parsed_id = uuid.UUID(alert_id)
    except ValueError as exc:
        raise VaultIQError(400, "INVALID_REQUEST", "Invalid alert identifier.") from exc

    alert = db.get(SecurityAlert, parsed_id)
    if alert is None:
        raise VaultIQError(404, "RESOURCE_NOT_FOUND", "Alert not found.")

    alert.status = payload.status
    if payload.resolution_note is not None:
        alert.resolution_note = payload.resolution_note.strip()
    if payload.status == AlertStatus.RESOLVED:
        alert.resolved_by = admin.id
        alert.resolved_at = utc_now()

    correlation_id = get_request_id(request)
    record_audit(
        db,
        actor_id=admin.id,
        action=f"alert.status.{payload.status.value}",
        resource_type="alert",
        resource_id=str(alert.id),
        outcome="success",
        reason_code="ALERT_RESOLVED" if payload.status == AlertStatus.RESOLVED else "ALERT_UPDATED",
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(alert)
    serialized = _serialize_alert(db, alert)
    alerts_manager.broadcast_sync(
        "alert.updated",
        {"alert_id": serialized["id"], "status": serialized["status"]},
    )
    return {"alert": serialized, "request_id": correlation_id}


@router.get("/audit-logs")
def list_audit_logs(
    actor_id: str | None = Query(default=None),
    action: str | None = Query(default=None),
    resource_type: str | None = Query(default=None),
    resource_id: str | None = Query(default=None),
    outcome: str | None = Query(default=None),
    reason_code: str | None = Query(default=None),
    correlation_id: str | None = Query(default=None),
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    filters = []
    if action:
        filters.append(func.lower(AuditLog.action).like(f"%{action.strip().lower()}%"))
    if resource_type and resource_type != "all":
        filters.append(AuditLog.resource_type == resource_type)
    if resource_id:
        filters.append(AuditLog.resource_id == resource_id)
    if outcome and outcome != "all":
        filters.append(AuditLog.outcome == outcome)
    if reason_code:
        filters.append(func.lower(AuditLog.reason_code).like(f"%{reason_code.strip().lower()}%"))
    if correlation_id:
        filters.append(func.lower(AuditLog.correlation_id).like(f"%{correlation_id.strip().lower()}%"))
    if from_time is not None:
        filters.append(AuditLog.timestamp >= from_time)
    if to_time is not None:
        filters.append(AuditLog.timestamp <= to_time)

    rows = db.scalars(
        select(AuditLog)
        .where(*filters)
        .order_by(AuditLog.timestamp.desc())
    ).all()

    actor_ids = {r.actor_id for r in rows if r.actor_id is not None}
    actor_labels: dict[uuid.UUID, str] = {}
    if actor_ids:
        for u in db.scalars(select(User).where(User.id.in_(actor_ids))):
            actor_labels[u.id] = f"{u.employee_code} ({u.name})"

    if actor_id and actor_id.strip():
        needle = actor_id.strip().lower()
        rows = [
            r
            for r in rows
            if (r.actor_id and needle in str(r.actor_id).lower())
            or (r.actor_id and needle in actor_labels.get(r.actor_id, "").lower())
        ]

    total = len(rows)
    start = (page - 1) * page_size
    page_rows = rows[start : start + page_size]

    return {
        "items": [
            {
                "id": str(r.id),
                "actor_id": str(r.actor_id) if r.actor_id else "anonymous",
                "actor_label": actor_labels.get(r.actor_id, "anonymous") if r.actor_id else "anonymous",
                "action": r.action,
                "resource_type": r.resource_type,
                "resource_id": r.resource_id,
                "outcome": r.outcome,
                "reason_code": r.reason_code,
                "timestamp": r.timestamp.isoformat(),
                "correlation_id": r.correlation_id,
            }
            for r in page_rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }
