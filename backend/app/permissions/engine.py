"""Pure access policy evaluation engine implementing VaultIQ security invariants.

Rules (docs/PROJECT_SPEC.md FR-03, docs/API_CONTRACT.md Section 6):
1. Default access is DENY.
2. Explicit DENY ALWAYS overrides ALLOW (both user and group/department rules).
3. Expired policy or expired assignment is inactive.
4. Operation must be explicitly permitted ("read" or "download" in V1).
5. If approval_required is true, non-owner/non-admin requesters require an approved
   access request for that document and operation.
6. Only the document owner or an administrator may modify the access policy.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable


@dataclass(frozen=True)
class PolicyRuleInput:
    subject_type: str  # "user" | "group"
    subject_id: str  # employee_code / user_id OR department_id
    effect: str  # "allow" | "deny"
    operations: tuple[str, ...]
    expires_at: datetime | None = None


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    reason_code: str
    message: str


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _rule_matches_user(
    rule: PolicyRuleInput,
    *,
    user_id: str,
    employee_code: str,
    department_id: str,
) -> bool:
    if rule.subject_type == "user":
        return rule.subject_id == employee_code or rule.subject_id == user_id
    if rule.subject_type == "group":
        return rule.subject_id == department_id
    return False


def evaluate_access_policy(
    *,
    user_id: str,
    employee_code: str,
    department_id: str,
    user_role: str,
    owner_id: str,
    operation: str,
    default_effect: str,
    approval_required: bool,
    policy_expires_at: datetime | None,
    assignments: Iterable[PolicyRuleInput],
    has_approved_request: bool = False,
    now: datetime | None = None,
) -> PolicyDecision:
    current_time = _as_utc(now) if now is not None else datetime.now(timezone.utc)

    if operation not in {"read", "download"}:
        return PolicyDecision(
            allowed=False,
            reason_code="UNSUPPORTED_OPERATION",
            message="Only 'read' and 'download' operations are supported in V1.",
        )

    is_owner = user_id == owner_id
    is_admin = user_role == "admin"

    # Collect active rules matching requester + operation.
    active_matching: list[PolicyRuleInput] = []
    if policy_expires_at is None or _as_utc(policy_expires_at) > current_time:
        for rule in assignments:
            if rule.expires_at is not None and _as_utc(rule.expires_at) <= current_time:
                continue
            if operation not in rule.operations:
                continue
            if _rule_matches_user(
                rule,
                user_id=user_id,
                employee_code=employee_code,
                department_id=department_id,
            ):
                active_matching.append(rule)

    # Explicit DENY ALWAYS overrides ALLOW for non-admin requesters (and owners
    # cannot be silently bypassed if explicitly denied by an admin policy).
    if any(r.effect == "deny" for r in active_matching) and not is_admin:
        return PolicyDecision(
            allowed=False,
            reason_code="EXPLICIT_DENY_OVERRIDE",
            message="Access denied: an explicit DENY rule overrides any matching ALLOW assignment.",
        )

    # Administrators and document owners are permitted unless blocked above.
    if is_admin:
        return PolicyDecision(
            allowed=True,
            reason_code="ADMIN_POLICY_ALLOW",
            message="Administrator access permitted.",
        )
    if is_owner:
        return PolicyDecision(
            allowed=True,
            reason_code="OWNER_POLICY_ALLOW",
            message="Document owner access permitted.",
        )

    # Check policy expiry for regular requesters.
    if policy_expires_at is not None and _as_utc(policy_expires_at) <= current_time:
        return PolicyDecision(
            allowed=False,
            reason_code="POLICY_EXPIRED",
            message="Access denied: the document access policy has expired.",
        )

    # Default deny invariant: require an explicit active ALLOW rule.
    has_allow = default_effect == "deny" and any(r.effect == "allow" for r in active_matching)
    if not has_allow:
        return PolicyDecision(
            allowed=False,
            reason_code="DEFAULT_DENY_NO_ALLOW",
            message="Access denied: no active ALLOW rule grants this operation.",
        )

    if approval_required and not has_approved_request:
        return PolicyDecision(
            allowed=False,
            reason_code="APPROVAL_REQUIRED",
            message="Access denied: owner or administrator approval is required before access.",
        )

    return PolicyDecision(
        allowed=True,
        reason_code="POLICY_ALLOW",
        message="Policy authorization passed.",
    )
