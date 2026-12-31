"""Access request routes matching docs/API_CONTRACT.md Section 5.3."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.auth.dependencies import AuthenticatedContext, get_auth_context, require_user
from app.core.config import get_settings
from app.core.errors import VaultIQError, get_request_id
from app.core.security import utc_now
from app.db.models import (
    AccessPolicy,
    AccessRequest,
    AccessRequestStatus,
    Document,
    DocumentOperation,
    User,
    UserRole,
)
from app.db.session import get_db
from app.permissions.visibility import can_view_document

router = APIRouter(prefix="/api/v1", tags=["access-requests"])


class AccessRequestResponse(BaseModel):
    id: str
    document_id: str
    document_title: str
    document_sensitivity: str
    requester_id: str
    requester_name: str
    requester_department: str
    operation: Literal["read", "download"]
    justification: str | None
    status: Literal["pending", "approved", "rejected"]
    reviewer_id: str | None
    reviewer_name: str | None
    review_note: str | None
    reviewed_at: str | None
    expires_at: str | None
    created_at: str


class CreateAccessRequestPayload(BaseModel):
    operation: DocumentOperation
    justification: str | None = Field(default=None, max_length=1000)


class ReviewAccessRequestPayload(BaseModel):
    decision: Literal["approved", "rejected"]
    review_note: str | None = Field(default=None, max_length=1000)
    expires_in_minutes: int | None = Field(default=None, ge=1, le=1440)


def _serialize_request(
    db: Session,
    req: AccessRequest,
    *,
    viewer: User | None = None,
) -> AccessRequestResponse:
    doc = db.get(Document, req.document_id)
    requester = db.get(User, req.requester_id)
    reviewer = db.get(User, req.reviewer_id) if req.reviewer_id else None
    policy = (
        db.scalar(select(AccessPolicy).where(AccessPolicy.document_id == doc.id))
        if doc is not None
        else None
    )
    can_see_title = (
        doc is not None
        and (viewer is None or can_view_document(db, viewer, doc, policy))
    )
    return AccessRequestResponse(
        id=str(req.id),
        document_id=str(req.document_id),
        document_title=doc.title if (doc is not None and can_see_title) else "Restricted Document",
        document_sensitivity=doc.sensitivity.value if (doc is not None and can_see_title) else "restricted",
        requester_id=str(req.requester_id),
        requester_name=requester.name if requester else "Unknown",
        requester_department=requester.department.name if requester else "Unknown",
        operation=req.operation.value,  # type: ignore[arg-type]
        justification=req.justification,
        status=req.status.value,  # type: ignore[arg-type]
        reviewer_id=str(req.reviewer_id) if req.reviewer_id else None,
        reviewer_name=reviewer.name if reviewer else None,
        review_note=req.review_note,
        reviewed_at=req.reviewed_at.isoformat() if req.reviewed_at else None,
        expires_at=req.expires_at.isoformat() if req.expires_at else None,
        created_at=req.created_at.isoformat(),
    )


@router.get("/access-requests")
def list_access_requests(
    scope: Literal["mine", "incoming", "all"] = Query(default="mine"),
    status: AccessRequestStatus | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict:
    filters = []
    if scope == "mine":
        filters.append(AccessRequest.requester_id == current_user.id)
    elif scope == "incoming":
        owned_ids = db.scalars(select(Document.id).where(Document.owner_id == current_user.id)).all()
        if not owned_ids:
            return {"items": [], "total": 0, "page": page, "page_size": page_size}
        filters.append(AccessRequest.document_id.in_(owned_ids))
    elif current_user.role.name != UserRole.ADMIN:
        owned_ids = db.scalars(select(Document.id).where(Document.owner_id == current_user.id)).all()
        if owned_ids:
            filters.append(
                (AccessRequest.requester_id == current_user.id)
                | AccessRequest.document_id.in_(owned_ids)
            )
        else:
            filters.append(AccessRequest.requester_id == current_user.id)

    if status is not None:
        filters.append(AccessRequest.status == status)

    total = db.scalar(select(func.count()).select_from(AccessRequest).where(*filters)) or 0
    rows = db.scalars(
        select(AccessRequest)
        .where(*filters)
        .order_by(AccessRequest.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [_serialize_request(db, r, viewer=current_user) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/documents/{document_id}/access-requests", status_code=201)
def create_access_request(
    document_id: str,
    payload: CreateAccessRequestPayload,
    request: Request,
    ctx: AuthenticatedContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError as exc:
        raise VaultIQError(400, "INVALID_REQUEST", "Invalid document identifier.") from exc

    doc = db.get(Document, doc_uuid)
    if doc is None:
        raise VaultIQError(404, "RESOURCE_NOT_FOUND", "Document not found.")
    policy = db.scalar(select(AccessPolicy).where(AccessPolicy.document_id == doc.id))
    if not can_view_document(db, ctx.user, doc, policy):
        raise VaultIQError(404, "RESOURCE_NOT_FOUND", "Document not found.")

    req = AccessRequest(
        document_id=doc.id,
        requester_id=ctx.user.id,
        operation=payload.operation,
        justification=payload.justification.strip() if payload.justification else None,
        status=AccessRequestStatus.PENDING,
    )
    db.add(req)
    db.flush()

    record_audit(
        db,
        actor_id=ctx.user.id,
        action="access_request.create",
        resource_type="access_request",
        resource_id=str(req.id),
        outcome="success",
        reason_code="REQUEST_SUBMITTED",
        correlation_id=get_request_id(request),
    )
    db.commit()
    db.refresh(req)
    return {"access_request": _serialize_request(db, req, viewer=ctx.user)}


@router.post("/access-requests/{request_id}/review")
def review_access_request(
    request_id: str,
    payload: ReviewAccessRequestPayload,
    request: Request,
    ctx: AuthenticatedContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    try:
        req_uuid = uuid.UUID(request_id)
    except ValueError as exc:
        raise VaultIQError(400, "INVALID_REQUEST", "Invalid access request identifier.") from exc

    access_req = db.get(AccessRequest, req_uuid)
    if access_req is None:
        raise VaultIQError(404, "RESOURCE_NOT_FOUND", "Access request not found.")

    doc = db.get(Document, access_req.document_id)
    if ctx.user.role.name != UserRole.ADMIN and (doc is None or doc.owner_id != ctx.user.id):
        raise VaultIQError(
            403,
            "FORBIDDEN",
            "Only the document owner or an administrator may review this request.",
        )

    if access_req.status != AccessRequestStatus.PENDING:
        raise VaultIQError(409, "CONFLICT", "This access request has already been reviewed.")

    reviewed_at = utc_now()
    access_req.status = AccessRequestStatus(payload.decision)
    access_req.reviewer_id = ctx.user.id
    access_req.review_note = payload.review_note.strip() if payload.review_note else None
    access_req.reviewed_at = reviewed_at
    if payload.decision == "approved":
        ttl_minutes = payload.expires_in_minutes or get_settings().approval_grant_ttl_minutes
        access_req.expires_at = reviewed_at + timedelta(minutes=ttl_minutes)
    else:
        access_req.expires_at = None

    correlation_id = get_request_id(request)
    record_audit(
        db,
        actor_id=ctx.user.id,
        action="access_request.review",
        resource_type="access_request",
        resource_id=str(access_req.id),
        outcome="allowed" if payload.decision == "approved" else "denied",
        reason_code="REQUEST_APPROVED" if payload.decision == "approved" else "REQUEST_REJECTED",
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(access_req)
    return {
        "access_request": _serialize_request(db, access_req, viewer=ctx.user),
        "request_id": correlation_id,
    }
