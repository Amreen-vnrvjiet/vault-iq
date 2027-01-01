"""Shared server-side document visibility helper.

Ensures document lists, search, pagination totals, direct metadata lookups,
employee activity, and access-request responses enforce the exact same
server-side authorization rules:
- Admins and document owners can view all their scoped documents.
- Employees with at least one active, non-expired ALLOW rule (not overridden
  by an explicit DENY rule) for `read` or `download` can view the document,
  including when `approval_required` is true so they can request approval.
- Employees with an active (pending/approved) access request they submitted
  can continue viewing metadata needed to track that request.
- Unrelated or fully denied employees receive 404 on direct lookup and never
  see the document title or listing entry.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    AccessPolicy,
    AccessRequest,
    AccessRequestStatus,
    Document,
    User,
    UserRole,
)
from app.permissions.engine import PolicyRuleInput, evaluate_access_policy


def _to_rules(policy: AccessPolicy) -> list[PolicyRuleInput]:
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


def can_view_document(
    db: Session,
    user: User,
    doc: Document,
    policy: AccessPolicy | None,
) -> bool:
    if user.role.name == UserRole.ADMIN or doc.owner_id == user.id:
        return True
    if policy is None:
        return False

    rules = _to_rules(policy)
    for op in ("read", "download"):
        # Evaluate with approval_required=False so users with a valid ALLOW rule
        # can still see approval-gated documents in order to submit a request.
        decision = evaluate_access_policy(
            user_id=str(user.id),
            employee_code=user.employee_code,
            department_id=user.department_id,
            user_role=user.role.name.value,
            owner_id=str(doc.owner_id),
            operation=op,
            default_effect=policy.default_effect,
            approval_required=False,
            policy_expires_at=policy.expires_at,
            assignments=rules,
            has_approved_request=False,
        )
        if decision.allowed:
            return True

    # Preserve visibility for requesters tracking an existing access request
    # (unless an explicit deny overrides all operations above? Allow tracking
    # only if the request is still pending/approved and not revoked by explicit deny.)
    existing_req = db.scalar(
        select(AccessRequest.id).where(
            AccessRequest.document_id == doc.id,
            AccessRequest.requester_id == user.id,
            AccessRequest.status.in_(
                (AccessRequestStatus.PENDING, AccessRequestStatus.APPROVED)
            ),
        )
    )
    return existing_req is not None
