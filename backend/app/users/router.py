"""Routes for current user profile/activity and admin user/department/role management."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.auth.dependencies import require_admin, require_user
from app.core.errors import VaultIQError, get_request_id
from app.core.security import hash_password, utc_now
from app.db.models import (
    AccessPolicy,
    ActivityLog,
    Department,
    Document,
    Role,
    User,
    UserRole,
    UserSession,
    UserStatus,
)
from app.db.session import get_db
from app.permissions.visibility import can_view_document
from app.users.schemas import (
    ActivityEventResponse,
    ActivityListEnvelope,
    CreateDepartmentRequest,
    CreateUserRequest,
    DepartmentEnvelope,
    DepartmentListEnvelope,
    DepartmentResponse,
    RoleListEnvelope,
    RoleResponse,
    UpdateUserRequest,
    UserListEnvelope,
    UserMeEnvelope,
    to_user_profile_response,
)

users_router = APIRouter(prefix="/api/v1/users", tags=["users"])
admin_users_router = APIRouter(prefix="/api/v1/admin", tags=["admin-users"])


@users_router.get("/me", response_model=UserMeEnvelope)
def get_me(current_user: User = Depends(require_user)) -> UserMeEnvelope:
    return UserMeEnvelope(user=to_user_profile_response(current_user))


@users_router.get("/me/activity", response_model=ActivityListEnvelope)
def get_my_activity(
    event_type: str | None = Query(default=None),
    outcome: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> ActivityListEnvelope:
    filters = [ActivityLog.user_id == current_user.id]
    if event_type:
        filters.append(ActivityLog.event_type == event_type)
    if outcome and outcome != "all":
        filters.append(ActivityLog.outcome == outcome)

    total = db.scalar(select(func.count()).select_from(ActivityLog).where(*filters)) or 0
    rows = db.scalars(
        select(ActivityLog)
        .where(*filters)
        .order_by(ActivityLog.event_time.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    doc_ids = {r.document_id for r in rows if r.document_id is not None}
    visible_titles: dict[uuid.UUID, str] = {}
    if doc_ids:
        docs_by_id = {
            d.id: d for d in db.scalars(select(Document).where(Document.id.in_(doc_ids)))
        }
        policies_by_doc = {
            p.document_id: p
            for p in db.scalars(
                select(AccessPolicy).where(AccessPolicy.document_id.in_(doc_ids))
            )
        }
        for d_id, doc in docs_by_id.items():
            if can_view_document(db, current_user, doc, policies_by_doc.get(d_id)):
                visible_titles[d_id] = doc.title

    items = [
        ActivityEventResponse(
            id=str(r.id),
            event_type=r.event_type,
            event_time=r.event_time,
            document_id=str(r.document_id) if (r.document_id and r.document_id in visible_titles) else None,
            document_title=visible_titles.get(r.document_id) if r.document_id else None,
            operation=r.operation,
            outcome=r.outcome,
            reason_code=r.reason_code,
            device_ref=r.device_ref,
        )
        for r in rows
    ]
    return ActivityListEnvelope(items=items, total=total, page=page, page_size=page_size)


@admin_users_router.get("/users", response_model=UserListEnvelope)
def list_users(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserListEnvelope:
    users = db.scalars(select(User).order_by(User.created_at.desc())).all()
    return UserListEnvelope(items=[to_user_profile_response(u) for u in users])


@admin_users_router.post("/users", response_model=UserMeEnvelope, status_code=201)
def create_user(
    payload: CreateUserRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserMeEnvelope:
    normalized_email = payload.email.strip().lower()
    if db.scalar(select(User).where(User.email == normalized_email)) is not None:
        raise VaultIQError(409, "CONFLICT", "A user with this email already exists.")
    if db.scalar(select(User).where(User.employee_code == payload.employee_code)) is not None:
        raise VaultIQError(409, "CONFLICT", "A user with this employee code already exists.")

    role = db.scalar(select(Role).where(Role.name == payload.role))
    if role is None:
        raise VaultIQError(400, "INVALID_REQUEST", "Requested role does not exist.")

    department = db.get(Department, payload.department_id)
    if department is None:
        raise VaultIQError(400, "INVALID_REQUEST", "Requested department does not exist.")

    user = User(
        employee_code=payload.employee_code,
        name=payload.name.strip(),
        email=normalized_email,
        password_hash=hash_password(payload.password),
        role_id=role.id,
        department_id=department.id,
        status=UserStatus.ACTIVE,
    )
    db.add(user)
    db.flush()

    record_audit(
        db,
        actor_id=admin.id,
        action="user.create",
        resource_type="user",
        resource_id=str(user.id),
        outcome="success",
        reason_code="USER_CREATED",
        correlation_id=get_request_id(request),
    )
    db.commit()
    db.refresh(user)
    return UserMeEnvelope(user=to_user_profile_response(user))


@admin_users_router.patch("/users/{user_id}", response_model=UserMeEnvelope)
def update_user(
    user_id: str,
    payload: UpdateUserRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserMeEnvelope:
    try:
        parsed_id = uuid.UUID(user_id)
    except ValueError as exc:
        raise VaultIQError(400, "INVALID_REQUEST", "Invalid user identifier.") from exc

    user = db.get(User, parsed_id)
    if user is None:
        raise VaultIQError(404, "RESOURCE_NOT_FOUND", "User not found.")

    if payload.status == UserStatus.SUSPENDED and user.id == admin.id:
        raise VaultIQError(409, "CONFLICT", "Administrators cannot suspend their own active account.")

    if payload.name is not None:
        user.name = payload.name.strip()

    if payload.department_id is not None:
        dept = db.get(Department, payload.department_id)
        if dept is None:
            raise VaultIQError(400, "INVALID_REQUEST", "Requested department does not exist.")
        user.department_id = dept.id

    if payload.role is not None:
        role = db.scalar(select(Role).where(Role.name == payload.role))
        if role is None:
            raise VaultIQError(400, "INVALID_REQUEST", "Requested role does not exist.")
        user.role_id = role.id

    action = "user.update"
    reason_code = "USER_UPDATED"
    if payload.status is not None:
        user.status = payload.status
        if payload.status == UserStatus.SUSPENDED:
            # Immediately revoke all active sessions for suspended accounts.
            db.execute(
                update(UserSession)
                .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
                .values(revoked_at=utc_now())
            )
            action = "user.suspend"
            reason_code = "ACCOUNT_SUSPENDED"

    record_audit(
        db,
        actor_id=admin.id,
        action=action,
        resource_type="user",
        resource_id=str(user.id),
        outcome="success",
        reason_code=reason_code,
        correlation_id=get_request_id(request),
    )
    db.commit()
    db.refresh(user)
    return UserMeEnvelope(user=to_user_profile_response(user))


@admin_users_router.get("/departments", response_model=DepartmentListEnvelope)
def list_departments(
    _user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> DepartmentListEnvelope:
    depts = db.scalars(select(Department).order_by(Department.name.asc())).all()
    return DepartmentListEnvelope(items=[DepartmentResponse(id=d.id, name=d.name) for d in depts])


@admin_users_router.post("/departments", response_model=DepartmentEnvelope, status_code=201)
def create_department(
    payload: CreateDepartmentRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> DepartmentEnvelope:
    clean_name = payload.name.strip()
    if db.scalar(select(Department).where(func.lower(Department.name) == clean_name.lower())) is not None:
        raise VaultIQError(409, "CONFLICT", "Department with this name already exists.")

    dept = Department(name=clean_name)
    db.add(dept)
    db.flush()

    record_audit(
        db,
        actor_id=admin.id,
        action="department.create",
        resource_type="department",
        resource_id=dept.id,
        outcome="success",
        reason_code="DEPARTMENT_CREATED",
        correlation_id=get_request_id(request),
    )
    db.commit()
    return DepartmentEnvelope(department=DepartmentResponse(id=dept.id, name=dept.name))


@admin_users_router.get("/roles", response_model=RoleListEnvelope)
def list_roles(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> RoleListEnvelope:
    roles = db.scalars(select(Role).order_by(Role.name.asc())).all()
    return RoleListEnvelope(
        items=[
            RoleResponse(id=r.id, name=r.name.value)  # type: ignore[arg-type]
            for r in roles
        ]
    )
