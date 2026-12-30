"""Pydantic schemas for users, personal activity, departments, and roles."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.db.models import User, UserRole, UserStatus


class UserProfileResponse(BaseModel):
    id: str
    employee_code: str
    name: str
    email: str
    role: Literal["employee", "admin"]
    department_id: str
    department_name: str
    status: Literal["active", "suspended"]
    created_at: datetime


class UserMeEnvelope(BaseModel):
    user: UserProfileResponse


class UserListEnvelope(BaseModel):
    items: list[UserProfileResponse]


class CreateUserRequest(BaseModel):
    employee_code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=256)
    role: UserRole = UserRole.EMPLOYEE
    department_id: str = Field(min_length=1, max_length=36)


class UpdateUserRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    role: UserRole | None = None
    department_id: str | None = Field(default=None, min_length=1, max_length=36)
    status: UserStatus | None = None


class DepartmentResponse(BaseModel):
    id: str
    name: str


class DepartmentEnvelope(BaseModel):
    department: DepartmentResponse


class DepartmentListEnvelope(BaseModel):
    items: list[DepartmentResponse]


class CreateDepartmentRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)


class RoleResponse(BaseModel):
    id: str
    name: Literal["employee", "admin"]


class RoleListEnvelope(BaseModel):
    items: list[RoleResponse]


class ActivityEventResponse(BaseModel):
    id: str
    event_type: str
    event_time: datetime
    document_id: str | None
    document_title: str | None
    operation: str | None
    outcome: str
    reason_code: str
    device_ref: str


class ActivityListEnvelope(BaseModel):
    items: list[ActivityEventResponse]
    total: int
    page: int
    page_size: int


def to_user_profile_response(user: User) -> UserProfileResponse:
    return UserProfileResponse(
        id=str(user.id),
        employee_code=user.employee_code,
        name=user.name,
        email=user.email,
        role=user.role.name.value,  # type: ignore[arg-type]
        department_id=user.department_id,
        department_name=user.department.name,
        status=user.status.value,  # type: ignore[arg-type]
        created_at=user.created_at,
    )
