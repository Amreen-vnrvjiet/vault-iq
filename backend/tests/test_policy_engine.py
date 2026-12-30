"""Exhaustive unit tests for VaultIQ access policy precedence rules."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.permissions.engine import PolicyRuleInput, evaluate_access_policy


NOW = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)


def _eval(assignments, **overrides):
    params = dict(
        user_id="usr_emp",
        employee_code="emp_001",
        department_id="dept_eng",
        user_role="employee",
        owner_id="usr_owner",
        operation="read",
        default_effect="deny",
        approval_required=False,
        policy_expires_at=None,
        assignments=assignments,
        has_approved_request=False,
        now=NOW,
    )
    params.update(overrides)
    return evaluate_access_policy(**params)


def test_default_deny_when_no_matching_allow() -> None:
    res = _eval([])
    assert not res.allowed
    assert res.reason_code == "DEFAULT_DENY_NO_ALLOW"


def test_allow_read_does_not_grant_download() -> None:
    rules = [PolicyRuleInput("group", "dept_eng", "allow", ("read",))]
    assert _eval(rules, operation="read").allowed
    dl = _eval(rules, operation="download")
    assert not dl.allowed
    assert dl.reason_code == "DEFAULT_DENY_NO_ALLOW"


def test_explicit_deny_overrides_group_and_user_allow() -> None:
    rules = [
        PolicyRuleInput("group", "dept_eng", "allow", ("read", "download")),
        PolicyRuleInput("user", "emp_001", "allow", ("read", "download")),
        PolicyRuleInput("user", "emp_001", "deny", ("read",)),
    ]
    read_res = _eval(rules, operation="read")
    assert not read_res.allowed
    assert read_res.reason_code == "EXPLICIT_DENY_OVERRIDE"

    # Explicit deny on read must not block an allowed download rule.
    assert _eval(rules, operation="download").allowed


def test_expired_assignment_and_expired_policy_are_inactive() -> None:
    expired = NOW - timedelta(minutes=5)
    future = NOW + timedelta(days=1)

    expired_allow = [PolicyRuleInput("user", "emp_001", "allow", ("read",), expires_at=expired)]
    assert not _eval(expired_allow).allowed

    # An expired DENY no longer blocks an active ALLOW.
    expired_deny = [
        PolicyRuleInput("group", "dept_eng", "allow", ("read",), expires_at=future),
        PolicyRuleInput("user", "emp_001", "deny", ("read",), expires_at=expired),
    ]
    assert _eval(expired_deny).allowed

    # Whole policy expiry denies regular users.
    expired_policy_res = _eval(
        [PolicyRuleInput("group", "dept_eng", "allow", ("read",))],
        policy_expires_at=expired,
    )
    assert not expired_policy_res.allowed
    assert expired_policy_res.reason_code == "POLICY_EXPIRED"


def test_approval_required_gates_access() -> None:
    rules = [PolicyRuleInput("group", "dept_eng", "allow", ("read",))]
    blocked = _eval(rules, approval_required=True, has_approved_request=False)
    assert not blocked.allowed
    assert blocked.reason_code == "APPROVAL_REQUIRED"

    ok = _eval(rules, approval_required=True, has_approved_request=True)
    assert ok.allowed


def test_unsupported_operation_is_denied() -> None:
    rules = [PolicyRuleInput("group", "dept_eng", "allow", ("read", "download"))]
    res = _eval(rules, operation="edit")
    assert not res.allowed
    assert res.reason_code == "UNSUPPORTED_OPERATION"
