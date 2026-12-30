"""Pydantic schemas for auth endpoints."""

from pydantic import BaseModel, EmailStr, Field

from app.users.schemas import UserProfileResponse


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)
    device_ref: str | None = Field(default=None, max_length=64)


class LoginResponse(BaseModel):
    user: UserProfileResponse


class LogoutResponse(BaseModel):
    ok: bool = True
