"""Document upload, listing, policy management, and gated retrieval routes.

Decision order on POST /api/v1/documents/{id}/access (docs/API_CONTRACT.md Section 7):
1. Authenticate requester.
2. Resolve document & requested operation.
3. Evaluate explicit deny and authorization policy.
4. If unauthorized, deny immediately & audit (zero decryption).
5. If RISK_SERVICE_ENABLED is true, require risk evaluation (fail safe if unavailable).
6. Unwrap DEK & perform authenticated AES-256-GCM decryption (fail closed).
7. Deliver bytes with authenticated headers and audit outcome.
"""

from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.service import record_activity, record_audit
from app.auth.dependencies import AuthenticatedContext, get_auth_context, require_user
from app.core.config import get_settings
from app.core.errors import VaultIQError, get_request_id
from app.core.security import utc_now
from app.crypto.service import (
    CryptoConfigurationError,
    DecryptionError,
    EncryptedStorage,
    decrypt_document_bytes,
    encrypt_document_bytes,
    load_kek_from_base64,
)
from app.db.models import (
    AccessPolicy,
    AccessRequest,
    AccessRequestStatus,
    AlertStatus,
    Department,
    Document,
    DocumentKey,
    DocumentOperation,
    DocumentStatus,
    PolicyAssignment,
    RiskAssessment,
    RiskLevel,
    SecurityAlert,
    SensitivityLevel,
    User,
    UserRole,
)
from app.db.session import get_db
from app.documents.schemas import (
    AccessPolicyInput,
    AccessPolicyResponse,
    DocumentAccessRequest,
    DocumentEnvelope,
    DocumentListEnvelope,
    DocumentSummaryResponse,
    DocumentUploadEnvelope,
    PolicyAssignmentResponse,
    PolicyEnvelope,
    PolicySummaryResponse,
    PolicyUpdateEnvelope,
)
from app.documents.validators import validate_upload_content
from app.permissions.engine import PolicyRuleInput, evaluate_access_policy
from app.permissions.visibility import can_view_document
from app.risk_client.client import RiskServiceClient, RiskServiceError
from app.risk_client.features import build_risk_context_v2, build_risk_history_v2
from app.risk_client.schemas import DocumentRiskMetadata, RiskAssessmentRequestV2
from app.ws.router import alerts_manager

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])


def get_risk_client() -> RiskServiceClient:
    return RiskServiceClient()


def _parse_uuid(raw_id: str, label: str = "document") -> uuid.UUID:
    try:
        return uuid.UUID(raw_id)
    except ValueError as exc:
        raise VaultIQError(400, "INVALID_REQUEST", f"Invalid {label} identifier.") from exc


def _to_policy_rules(policy: AccessPolicy) -> list[PolicyRuleInput]:
    return [
        PolicyRuleInput(
            subject_type=a.subject_type.value,
            subject_id=a.subject_id,
            effect=a.effect.value,
            operations=tuple(a.operations),
            expires_at=a.expires_at,
        )
        for a in policy.assignments
    ]


def _has_approved_request(
    db: Session,
    *,
    document_id: uuid.UUID,
    user_id: uuid.UUID,
    operation: str,
) -> bool:
    now_utc = utc_now()
    existing = db.scalar(
        select(AccessRequest.id).where(
            AccessRequest.document_id == document_id,
            AccessRequest.requester_id == user_id,
            AccessRequest.operation == DocumentOperation(operation),
            AccessRequest.status == AccessRequestStatus.APPROVED,
            AccessRequest.expires_at.is_not(None),
            AccessRequest.expires_at > now_utc,
        )
    )
    return existing is not None


def _compute_permitted_ops(db: Session, user: User, doc: Document, policy: AccessPolicy) -> list[str]:
    rules = _to_policy_rules(policy)
    permitted: list[str] = []
    for op in ("read", "download"):
        approved = (
            _has_approved_request(db, document_id=doc.id, user_id=user.id, operation=op)
            if policy.approval_required
            else False
        )
        decision = evaluate_access_policy(
            user_id=str(user.id),
            employee_code=user.employee_code,
            department_id=user.department_id,
            user_role=user.role.name.value,
            owner_id=str(doc.owner_id),
            operation=op,
            default_effect=policy.default_effect,
            approval_required=policy.approval_required,
            policy_expires_at=policy.expires_at,
            assignments=rules,
            has_approved_request=approved,
        )
        if decision.allowed:
            permitted.append(op)
    return permitted


def _to_document_summary(
    db: Session,
    user: User,
    doc: Document,
    policy: AccessPolicy,
) -> DocumentSummaryResponse:
    return DocumentSummaryResponse(
        id=str(doc.id),
        title=doc.title,
        description=doc.description,
        sensitivity=doc.sensitivity,
        owner_id=str(doc.owner_id),
        owner_name=doc.owner.name,
        file_name=doc.original_filename,
        content_type=doc.content_type,
        file_size_bytes=doc.file_size_bytes,
        algorithm=doc.algorithm,
        key_version=doc.key_version,
        status=doc.status,
        permitted_operations=_compute_permitted_ops(db, user, doc, policy),  # type: ignore[arg-type]
        policy_summary=PolicySummaryResponse(
            default_effect="deny",
            approval_required=policy.approval_required,
            expires_at=policy.expires_at,
        ),
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


def _to_policy_response(db: Session, doc: Document, policy: AccessPolicy) -> AccessPolicyResponse:
    dept_ids = {a.subject_id for a in policy.assignments if a.subject_type.value == "group"}
    user_refs = {a.subject_id for a in policy.assignments if a.subject_type.value == "user"}

    dept_labels: dict[str, str] = {}
    if dept_ids:
        for d_id, d_name in db.execute(select(Department.id, Department.name).where(Department.id.in_(dept_ids))):
            dept_labels[d_id] = d_name

    user_labels: dict[str, str] = {}
    if user_refs:
        for u in db.scalars(select(User).where(User.employee_code.in_(user_refs))):
            user_labels[u.employee_code] = f"{u.name} ({u.employee_code})"

    assignments = [
        PolicyAssignmentResponse(
            subject_type=a.subject_type.value,  # type: ignore[arg-type]
            subject_id=a.subject_id,
            subject_label=(
                dept_labels.get(a.subject_id, a.subject_id)
                if a.subject_type.value == "group"
                else user_labels.get(a.subject_id, a.subject_id)
            ),
            effect=a.effect.value,  # type: ignore[arg-type]
            operations=[str(op) for op in a.operations],  # type: ignore[arg-type]
            expires_at=a.expires_at,
        )
        for a in policy.assignments
    ]
    return AccessPolicyResponse(
        document_id=str(doc.id),
        sensitivity=doc.sensitivity.value,  # type: ignore[arg-type]
        default_effect="deny",
        approval_required=policy.approval_required,
        expires_at=policy.expires_at,
        assignments=assignments,
    )


def _get_doc_and_policy(db: Session, document_id: uuid.UUID) -> tuple[Document, AccessPolicy]:
    doc = db.get(Document, document_id)
    if doc is None:
        raise VaultIQError(404, "RESOURCE_NOT_FOUND", "Document not found.")
    policy = db.scalar(select(AccessPolicy).where(AccessPolicy.document_id == doc.id))
    if policy is None:
        raise VaultIQError(500, "INTERNAL_ERROR", "Document access policy metadata is missing.")
    return doc, policy


@router.get("", response_model=DocumentListEnvelope)
def list_documents(
    search: str | None = Query(default=None),
    sensitivity: SensitivityLevel | None = Query(default=None),
    ownership: str = Query(default="all"),
    status: DocumentStatus | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> DocumentListEnvelope:
    filters = []
    if sensitivity is not None:
        filters.append(Document.sensitivity == sensitivity)
    if status is not None:
        filters.append(Document.status == status)
    if ownership == "owned":
        filters.append(Document.owner_id == current_user.id)
    elif ownership == "shared":
        filters.append(Document.owner_id != current_user.id)
    if search and search.strip():
        like = f"%{search.strip().lower()}%"
        filters.append(
            func.lower(Document.title).like(like) | func.lower(Document.original_filename).like(like)
        )

    docs = db.scalars(
        select(Document)
        .where(*filters)
        .order_by(Document.updated_at.desc())
    ).all()

    doc_ids = [d.id for d in docs]
    policy_map: dict[uuid.UUID, AccessPolicy] = {}
    if doc_ids:
        for pol in db.scalars(select(AccessPolicy).where(AccessPolicy.document_id.in_(doc_ids))):
            policy_map[pol.document_id] = pol

    visible_docs = [
        (d, policy_map[d.id])
        for d in docs
        if d.id in policy_map and can_view_document(db, current_user, d, policy_map[d.id])
    ]
    total = len(visible_docs)
    start = (page - 1) * page_size
    page_docs = visible_docs[start : start + page_size]

    items = [
        _to_document_summary(db, current_user, d, pol)
        for d, pol in page_docs
    ]
    return DocumentListEnvelope(items=items, total=total, page=page, page_size=page_size)


@router.post("", response_model=DocumentUploadEnvelope, status_code=201)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(..., min_length=2, max_length=200),
    description: str | None = Form(default=None, max_length=2000),
    sensitivity: SensitivityLevel = Form(...),
    policy: str = Form(...),
    is_honeyfile: bool = Form(default=False),
    ctx: AuthenticatedContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> DocumentUploadEnvelope:
    settings = get_settings()
    request_id = get_request_id(request)

    if is_honeyfile and ctx.user.role.name != UserRole.ADMIN:
        raise VaultIQError(
            403,
            "FORBIDDEN",
            "Only an administrator may designate a honeyfile document.",
        )

    try:
        parsed_policy = AccessPolicyInput.model_validate(json.loads(policy))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise VaultIQError(400, "INVALID_REQUEST", "Invalid access policy JSON payload.") from exc

    # Read up to max_upload_bytes + 1 so huge payloads are rejected safely.
    raw_bytes = await file.read(settings.max_upload_bytes + 1)
    safe_name, content_type = validate_upload_content(
        file.filename or "", raw_bytes, settings.max_upload_bytes
    )

    try:
        kek_bytes = load_kek_from_base64(settings.kek_base64)
    except CryptoConfigurationError as exc:
        raise VaultIQError(500, "INTERNAL_ERROR", "Server encryption key is not configured.") from exc

    doc_id = uuid.uuid4()
    storage_key = f"{doc_id.hex}.enc"

    package = encrypt_document_bytes(
        raw_bytes,
        document_id=str(doc_id),
        kek_bytes=kek_bytes,
        kek_key_id=settings.kek_key_id,
    )
    # Clear plaintext reference as soon as ciphertext is produced.
    del raw_bytes

    storage = EncryptedStorage(settings.encrypted_storage_dir)
    storage.write_ciphertext(storage_key, package.ciphertext)

    try:
        doc = Document(
            id=doc_id,
            owner_id=ctx.user.id,
            title=title.strip(),
            description=description.strip() if description and description.strip() else None,
            sensitivity=sensitivity,
            original_filename=safe_name,
            content_type=content_type,
            file_size_bytes=len(package.ciphertext) - 16,  # original plaintext length (tag=16B)
            storage_key=storage_key,
            algorithm=package.algorithm,
            nonce=package.nonce,
            key_version=package.kek_key_id,
            is_honeyfile=bool(is_honeyfile),
            status=DocumentStatus.ACTIVE,
        )
        db.add(doc)
        db.flush()

        db.add(
            DocumentKey(
                document_id=doc.id,
                wrapped_dek=package.wrapped_dek,
                kek_key_id=package.kek_key_id,
                wrapping_algorithm=package.wrapping_algorithm,
            )
        )

        db_policy = AccessPolicy(
            document_id=doc.id,
            default_effect="deny",
            approval_required=parsed_policy.approval_required,
            expires_at=parsed_policy.expires_at,
            created_by=ctx.user.id,
        )
        db.add(db_policy)
        db.flush()

        for item in parsed_policy.assignments:
            db.add(
                PolicyAssignment(
                    policy_id=db_policy.id,
                    subject_type=item.subject_type,
                    subject_id=item.subject_id,
                    effect=item.effect,
                    operations=[op.value for op in item.operations],
                    expires_at=item.expires_at,
                )
            )

        record_activity(
            db,
            user_id=ctx.user.id,
            session_id=f"sess_{ctx.session.id.hex[:12]}",
            event_type="document_upload",
            outcome="allowed",
            reason_code="ENCRYPTED_AND_STORED",
            device_ref=ctx.session.device_ref,
            document_id=doc.id,
        )
        record_audit(
            db,
            actor_id=ctx.user.id,
            action="document.upload",
            resource_type="document",
            resource_id=str(doc.id),
            outcome="success",
            reason_code="ENCRYPTED_AND_STORED",
            correlation_id=request_id,
        )
        record_audit(
            db,
            actor_id=ctx.user.id,
            action="policy.create",
            resource_type="policy",
            resource_id=str(doc.id),
            outcome="success",
            reason_code="POLICY_CREATED",
            correlation_id=request_id,
        )
        db.commit()
        db.refresh(doc)
        db.refresh(db_policy)
    except Exception:
        db.rollback()
        storage.delete_ciphertext(storage_key)
        raise

    return DocumentUploadEnvelope(
        document=_to_document_summary(db, ctx.user, doc, db_policy),
        policy=_to_policy_response(db, doc, db_policy),
        request_id=request_id,
    )


@router.get("/{document_id}", response_model=DocumentEnvelope)
def get_document(
    document_id: str,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> DocumentEnvelope:
    doc, policy = _get_doc_and_policy(db, _parse_uuid(document_id))
    if not can_view_document(db, current_user, doc, policy):
        raise VaultIQError(404, "RESOURCE_NOT_FOUND", "Document not found.")
    return DocumentEnvelope(document=_to_document_summary(db, current_user, doc, policy))


@router.get("/{document_id}/policy", response_model=PolicyEnvelope)
def get_document_policy(
    document_id: str,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> PolicyEnvelope:
    doc, policy = _get_doc_and_policy(db, _parse_uuid(document_id))
    if current_user.role.name != UserRole.ADMIN and doc.owner_id != current_user.id:
        raise VaultIQError(
            403,
            "FORBIDDEN",
            "Only the document owner or an authorized administrator may view this policy.",
        )
    return PolicyEnvelope(policy=_to_policy_response(db, doc, policy))


@router.put("/{document_id}/policy", response_model=PolicyUpdateEnvelope)
def update_document_policy(
    document_id: str,
    payload: AccessPolicyInput,
    request: Request,
    ctx: AuthenticatedContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> PolicyUpdateEnvelope:
    doc, policy = _get_doc_and_policy(db, _parse_uuid(document_id))
    if ctx.user.role.name != UserRole.ADMIN and doc.owner_id != ctx.user.id:
        raise VaultIQError(
            403,
            "FORBIDDEN",
            "Only the document owner or an authorized administrator may modify this policy.",
        )

    policy.default_effect = "deny"
    policy.approval_required = payload.approval_required
    policy.expires_at = payload.expires_at
    policy.assignments.clear()
    db.flush()

    for item in payload.assignments:
        policy.assignments.append(
            PolicyAssignment(
                policy_id=policy.id,
                subject_type=item.subject_type,
                subject_id=item.subject_id,
                effect=item.effect,
                operations=[op.value for op in item.operations],
                expires_at=item.expires_at,
            )
        )

    request_id = get_request_id(request)
    record_audit(
        db,
        actor_id=ctx.user.id,
        action="policy.update",
        resource_type="policy",
        resource_id=str(doc.id),
        outcome="success",
        reason_code="POLICY_UPDATED",
        correlation_id=request_id,
    )
    db.commit()
    db.refresh(policy)
    return PolicyUpdateEnvelope(policy=_to_policy_response(db, doc, policy), request_id=request_id)


@router.post("/{document_id}/access")
def access_document(
    document_id: str,
    payload: DocumentAccessRequest,
    request: Request,
    ctx: AuthenticatedContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    risk_client: RiskServiceClient = Depends(get_risk_client),
) -> Response:
    settings = get_settings()
    request_id = get_request_id(request)
    doc, policy = _get_doc_and_policy(db, _parse_uuid(document_id))
    device_ref = (payload.device_ref or ctx.session.device_ref or "dev_web").strip()[:64]
    op_value = payload.operation.value
    session_ref = f"sess_{ctx.session.id.hex[:12]}"

    # Step 3: Evaluate authorization policy FIRST (explicit deny > allow > default deny).
    approved = (
        _has_approved_request(db, document_id=doc.id, user_id=ctx.user.id, operation=op_value)
        if policy.approval_required
        else False
    )
    decision = evaluate_access_policy(
        user_id=str(ctx.user.id),
        employee_code=ctx.user.employee_code,
        department_id=ctx.user.department_id,
        user_role=ctx.user.role.name.value,
        owner_id=str(doc.owner_id),
        operation=op_value,
        default_effect=policy.default_effect,
        approval_required=policy.approval_required,
        policy_expires_at=policy.expires_at,
        assignments=_to_policy_rules(policy),
        has_approved_request=approved,
    )

    if not decision.allowed:
        record_activity(
            db,
            user_id=ctx.user.id,
            session_id=session_ref,
            event_type=f"document_{op_value}_request",
            outcome="denied",
            reason_code=decision.reason_code,
            device_ref=device_ref,
            document_id=doc.id,
            operation=op_value,
        )
        record_audit(
            db,
            actor_id=ctx.user.id,
            action=f"document.access.{op_value}",
            resource_type="document",
            resource_id=str(doc.id),
            outcome="denied",
            reason_code=decision.reason_code,
            correlation_id=request_id,
        )
        db.commit()
        raise VaultIQError(403, "POLICY_DENIED", decision.message)

    # Step 4b: Server-controlled honeyfile decoy gate (never cleared by policy or approval).
    honeyfile_flag: bool | None = (
        doc.is_honeyfile if isinstance(doc.is_honeyfile, bool) else None
    )

    if honeyfile_flag is True:
        event_time = utc_now()
        risk_assessment_row: RiskAssessment | None = None
        if settings.risk_service_enabled:
            try:
                readiness = risk_client.check_readiness()
                if readiness.ready and readiness.model_ready and readiness.contract_version == "2.0":
                    hf_context = build_risk_context_v2(
                        db,
                        user_id=ctx.user.id,
                        current_session_ref=session_ref,
                        current_device_ref=device_ref,
                        attempted_action=op_value,  # type: ignore[arg-type]
                        event_time=event_time,
                        honeyfile_access=True,
                        current_document_sensitivity=doc.sensitivity,
                        current_event_logged=False,
                        current_outcome="restricted",
                    )
                    hf_history = build_risk_history_v2(
                        db,
                        user_id=ctx.user.id,
                        current_session_ref=session_ref,
                        event_time=event_time,
                    )
                    hf_payload = RiskAssessmentRequestV2(
                        contract_version="2.0",
                        request_id=request_id,
                        user_id=ctx.user.employee_code,
                        session_id=session_ref,
                        event_time=event_time,
                        event_type=f"document_{op_value}_request",  # type: ignore[arg-type]
                        document=DocumentRiskMetadata(
                            document_id=str(doc.id),
                            sensitivity=doc.sensitivity.value,  # type: ignore[arg-type]
                            operation=op_value,  # type: ignore[arg-type]
                        ),
                        context=hf_context,
                        history=hf_history,
                    )
                    hf_resp = risk_client.assess(hf_payload)
                    reasons = list(hf_resp.reason_codes)
                    if "HONEYFILE_ACCESS" not in reasons:
                        reasons.append("HONEYFILE_ACCESS")
                    risk_assessment_row = RiskAssessment(
                        request_id=hf_resp.request_id,
                        user_id=ctx.user.id,
                        daily_anomaly_score=hf_resp.daily_anomaly_score,
                        session_anomaly_score=hf_resp.session_anomaly_score,
                        risk_score=hf_resp.risk_score,
                        risk_level=RiskLevel.HIGH,
                        recommendation="restrict",
                        model_version=hf_resp.model_version,
                        feature_schema_version=hf_resp.feature_schema_version,
                        reason_codes=reasons,
                        explanation=[item.model_dump() for item in hf_resp.explanation],
                        assessed_at=hf_resp.assessed_at,
                    )
            except RiskServiceError:
                risk_assessment_row = None

        if risk_assessment_row is None:
            risk_assessment_row = RiskAssessment(
                request_id=request_id,
                user_id=ctx.user.id,
                daily_anomaly_score=None,
                session_anomaly_score=None,
                risk_score=100.0,
                risk_level=RiskLevel.HIGH,
                recommendation="restrict",
                model_version="policy-honeyfile-gate-v1",
                feature_schema_version="v1",
                reason_codes=["HONEYFILE_ACCESS"],
                explanation=[],
                assessed_at=event_time,
            )

        db.add(risk_assessment_row)
        db.flush()
        hf_alert = SecurityAlert(
            user_id=ctx.user.id,
            document_id=doc.id,
            risk_assessment_id=risk_assessment_row.id,
            severity=RiskLevel.HIGH,
            status=AlertStatus.OPEN,
        )
        db.add(hf_alert)
        record_activity(
            db,
            user_id=ctx.user.id,
            session_id=session_ref,
            event_type=f"document_{op_value}_request",
            outcome="restricted",
            reason_code="HONEYFILE_ACCESS",
            device_ref=device_ref,
            document_id=doc.id,
            operation=op_value,
        )
        record_audit(
            db,
            actor_id=ctx.user.id,
            action=f"document.access.{op_value}",
            resource_type="document",
            resource_id=str(doc.id),
            outcome="restricted",
            reason_code="HONEYFILE_ACCESS",
            correlation_id=request_id,
        )
        db.commit()
        alerts_manager.broadcast_sync(
            "alert.created",
            {"alert_id": str(hf_alert.id), "severity": hf_alert.severity.value},
        )
        raise VaultIQError(
            403,
            "POLICY_DENIED",
            "Access restricted due to security policy violation. An administrator has been alerted.",
        )

    # Step 5: Behavioural Risk Intelligence Service (advisory restriction ONLY; never grants access).
    risk_decision_header = "disabled-phase3"
    approval_override_used = False
    if settings.risk_service_enabled:
        readiness = risk_client.check_readiness()
        if not (readiness.ready and readiness.model_ready and readiness.contract_version == "2.0"):
            record_activity(
                db,
                user_id=ctx.user.id,
                session_id=session_ref,
                event_type=f"document_{op_value}_request",
                outcome="failed",
                reason_code="RISK_SERVICE_UNAVAILABLE",
                device_ref=device_ref,
                document_id=doc.id,
                operation=op_value,
            )
            record_audit(
                db,
                actor_id=ctx.user.id,
                action=f"document.access.{op_value}",
                resource_type="document",
                resource_id=str(doc.id),
                outcome="failed",
                reason_code="RISK_SERVICE_UNAVAILABLE",
                correlation_id=request_id,
            )
            db.commit()
            raise VaultIQError(
                503,
                "RISK_SERVICE_UNAVAILABLE",
                "Risk service is not ready; protected access halted safely.",
            )

        event_time = utc_now()
        context = build_risk_context_v2(
            db,
            user_id=ctx.user.id,
            current_session_ref=session_ref,
            current_device_ref=device_ref,
            attempted_action=op_value,  # type: ignore[arg-type]
            event_time=event_time,
            honeyfile_access=honeyfile_flag,
            current_document_sensitivity=doc.sensitivity,
            current_event_logged=False,
        )
        history = build_risk_history_v2(
            db,
            user_id=ctx.user.id,
            current_session_ref=session_ref,
            event_time=event_time,
        )
        risk_payload = RiskAssessmentRequestV2(
            contract_version="2.0",
            request_id=request_id,
            user_id=ctx.user.employee_code,
            session_id=session_ref,
            event_time=event_time,
            event_type=f"document_{op_value}_request",  # type: ignore[arg-type]
            document=DocumentRiskMetadata(
                document_id=str(doc.id),
                sensitivity=doc.sensitivity.value,  # type: ignore[arg-type]
                operation=op_value,  # type: ignore[arg-type]
            ),
            context=context,
            history=history,
        )
        try:
            risk_resp = risk_client.assess(risk_payload)
        except RiskServiceError as exc:
            record_activity(
                db,
                user_id=ctx.user.id,
                session_id=session_ref,
                event_type=f"document_{op_value}_request",
                outcome="failed",
                reason_code=exc.code,
                device_ref=device_ref,
                document_id=doc.id,
                operation=op_value,
            )
            record_audit(
                db,
                actor_id=ctx.user.id,
                action=f"document.access.{op_value}",
                resource_type="document",
                resource_id=str(doc.id),
                outcome="failed",
                reason_code=exc.code,
                correlation_id=request_id,
            )
            db.commit()
            raise VaultIQError(503, exc.code, exc.message) from exc

        risk_decision_header = risk_resp.recommendation
        ra = RiskAssessment(
            request_id=risk_resp.request_id,
            user_id=ctx.user.id,
            daily_anomaly_score=risk_resp.daily_anomaly_score,
            session_anomaly_score=risk_resp.session_anomaly_score,
            risk_score=risk_resp.risk_score,
            risk_level=RiskLevel(risk_resp.risk_level),
            recommendation=risk_resp.recommendation,
            model_version=risk_resp.model_version,
            feature_schema_version=risk_resp.feature_schema_version,
            reason_codes=risk_resp.reason_codes,
            explanation=[item.model_dump() for item in risk_resp.explanation],
            assessed_at=risk_resp.assessed_at,
        )
        db.add(ra)
        db.flush()

        alert_created: SecurityAlert | None = None
        if risk_resp.risk_level in {"medium", "high"} or risk_resp.recommendation in {"step_up", "restrict"}:
            alert_created = SecurityAlert(
                user_id=ctx.user.id,
                document_id=doc.id,
                risk_assessment_id=ra.id,
                severity=RiskLevel(risk_resp.risk_level),
                status=AlertStatus.OPEN,
            )
            db.add(alert_created)
            db.flush()

        if risk_resp.recommendation == "step_up":
            has_active_approval = _has_approved_request(
                db,
                document_id=doc.id,
                user_id=ctx.user.id,
                operation=op_value,
            )
            if has_active_approval:
                approval_override_used = True
                if alert_created is not None:
                    db.flush()
                    alerts_manager.broadcast_sync(
                        "alert.created",
                        {"alert_id": str(alert_created.id), "severity": alert_created.severity.value},
                    )
            else:
                record_activity(
                    db,
                    user_id=ctx.user.id,
                    session_id=session_ref,
                    event_type=f"document_{op_value}_request",
                    outcome="step_up",
                    reason_code="STEP_UP_REQUIRED",
                    device_ref=device_ref,
                    document_id=doc.id,
                    operation=op_value,
                )
                record_audit(
                    db,
                    actor_id=ctx.user.id,
                    action=f"document.access.{op_value}",
                    resource_type="document",
                    resource_id=str(doc.id),
                    outcome="step_up",
                    reason_code="STEP_UP_REQUIRED",
                    correlation_id=request_id,
                )
                db.commit()
                if alert_created is not None:
                    alerts_manager.broadcast_sync(
                        "alert.created",
                        {"alert_id": str(alert_created.id), "severity": alert_created.severity.value},
                    )
                return JSONResponse(
                    status_code=202,
                    content={
                        "decision": "step_up",
                        "request_id": request_id,
                        "reason_code": "STEP_UP_REQUIRED",
                        "message": "Additional verification or administrator approval is required before decryption.",
                        "risk_level": risk_resp.risk_level,
                        "risk_score": risk_resp.risk_score,
                        "model_version": risk_resp.model_version,
                    },
                    headers={"X-Request-Id": request_id, "X-Risk-Decision": "step_up"},
                )

        if risk_resp.recommendation == "restrict":
            record_activity(
                db,
                user_id=ctx.user.id,
                session_id=session_ref,
                event_type=f"document_{op_value}_request",
                outcome="restricted",
                reason_code="RISK_HIGH_RESTRICT",
                device_ref=device_ref,
                document_id=doc.id,
                operation=op_value,
            )
            record_audit(
                db,
                actor_id=ctx.user.id,
                action=f"document.access.{op_value}",
                resource_type="document",
                resource_id=str(doc.id),
                outcome="restricted",
                reason_code="RISK_HIGH_RESTRICT",
                correlation_id=request_id,
            )
            db.commit()
            if alert_created is not None:
                alerts_manager.broadcast_sync(
                    "alert.created",
                    {"alert_id": str(alert_created.id), "severity": alert_created.severity.value},
                )
            raise VaultIQError(
                403,
                "POLICY_DENIED",
                "Access restricted due to elevated behavioural risk. An administrator has been alerted.",
            )

    # Step 7: Unwrap DEK & authenticate/decrypt ciphertext (fail closed on error).
    doc_key = db.scalar(select(DocumentKey).where(DocumentKey.document_id == doc.id))
    if doc_key is None:
        raise VaultIQError(500, "DECRYPTION_FAILED", "Document key metadata is missing.")

    try:
        kek_bytes = load_kek_from_base64(settings.kek_base64)
        ciphertext = EncryptedStorage(settings.encrypted_storage_dir).read_ciphertext(doc.storage_key)
        plaintext = decrypt_document_bytes(
            ciphertext=ciphertext,
            nonce=doc.nonce,
            wrapped_dek=doc_key.wrapped_dek,
            document_id=str(doc.id),
            kek_bytes=kek_bytes,
            kek_key_id=doc_key.kek_key_id,
        )
    except (CryptoConfigurationError, DecryptionError, FileNotFoundError, ValueError) as exc:
        record_activity(
            db,
            user_id=ctx.user.id,
            session_id=session_ref,
            event_type=f"document_{op_value}_request",
            outcome="failed",
            reason_code="DECRYPTION_FAILED",
            device_ref=device_ref,
            document_id=doc.id,
            operation=op_value,
        )
        record_audit(
            db,
            actor_id=ctx.user.id,
            action=f"document.access.{op_value}",
            resource_type="document",
            resource_id=str(doc.id),
            outcome="failed",
            reason_code="DECRYPTION_FAILED",
            correlation_id=request_id,
        )
        db.commit()
        raise VaultIQError(
            500,
            "DECRYPTION_FAILED",
            "Authenticated decryption failed. Document integrity could not be verified.",
        ) from exc

    final_reason_code = (
        "STEP_UP_APPROVED_OVERRIDE" if approval_override_used else decision.reason_code
    )
    record_activity(
        db,
        user_id=ctx.user.id,
        session_id=session_ref,
        event_type=f"document_{op_value}_request",
        outcome="allowed",
        reason_code=final_reason_code,
        device_ref=device_ref,
        document_id=doc.id,
        operation=op_value,
    )
    record_audit(
        db,
        actor_id=ctx.user.id,
        action=f"document.access.{op_value}",
        resource_type="document",
        resource_id=str(doc.id),
        outcome="allowed",
        reason_code=final_reason_code,
        correlation_id=request_id,
    )
    db.commit()

    disposition = "attachment" if op_value == "download" else "inline"
    resp_headers = {
        "Content-Disposition": f'{disposition}; filename="{doc.original_filename}"',
        "X-Request-Id": request_id,
        "X-Risk-Decision": risk_decision_header,
        "Cache-Control": "no-store",
    }
    if approval_override_used:
        resp_headers["X-Approval-Override"] = "true"
    return Response(
        content=plaintext,
        media_type=doc.content_type,
        headers=resp_headers,
    )
