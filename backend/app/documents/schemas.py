"""Pydantic schemas for documents, access policies, and retrieval."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.db.models import DocumentOperation, DocumentStatus, PolicyEffect, PolicySubjectType, SensitivityLevel


class PolicyAssignmentPayload(BaseModel):
    subject_type: PolicySubjectType
    subject_id: str = Field(min_length=1, max_length=80)
    effect: PolicyEffect
    operations: list[DocumentOperation] = Field(min_length=1, max_length=2)
    expires_at: datetime | None = None

    @field_validator("operations")
    @classmethod
    def unique_operations(cls, value: list[DocumentOperation]) -> list[DocumentOperation]:
        seen: list[DocumentOperation] = []
        for op in value:
            if op not in seen:
                seen.append(op)
        return seen


class PolicyAssignmentResponse(BaseModel):
    subject_type: Literal["user", "group"]
    subject_id: str
    subject_label: str | None = None
    effect: Literal["allow", "deny"]
    operations: list[Literal["read", "download"]]
    expires_at: datetime | None


class AccessPolicyInput(BaseModel):
    default_effect: Literal["deny"] = "deny"
    approval_required: bool = False
    expires_at: datetime | None = None
    assignments: list[PolicyAssignmentPayload] = Field(default_factory=list, max_length=200)


class AccessPolicyResponse(BaseModel):
    document_id: str
    sensitivity: Literal["public", "internal", "confidential", "restricted"]
    default_effect: Literal["deny"] = "deny"
    approval_required: bool
    expires_at: datetime | None
    assignments: list[PolicyAssignmentResponse]


class PolicySummaryResponse(BaseModel):
    default_effect: Literal["deny"] = "deny"
    approval_required: bool
    expires_at: datetime | None


class DocumentSummaryResponse(BaseModel):
    """Metadata only — never exposes storage_key, nonce, DEK, or KEK."""

    id: str
    title: str
    description: str | None
    sensitivity: SensitivityLevel
    owner_id: str
    owner_name: str
    file_name: str
    content_type: str
    file_size_bytes: int
    algorithm: str
    key_version: str
    status: DocumentStatus
    permitted_operations: list[Literal["read", "download"]]
    policy_summary: PolicySummaryResponse
    created_at: datetime
    updated_at: datetime


class DocumentListEnvelope(BaseModel):
    items: list[DocumentSummaryResponse]
    total: int
    page: int
    page_size: int


class DocumentEnvelope(BaseModel):
    document: DocumentSummaryResponse


class DocumentUploadEnvelope(BaseModel):
    document: DocumentSummaryResponse
    policy: AccessPolicyResponse
    request_id: str


class PolicyEnvelope(BaseModel):
    policy: AccessPolicyResponse


class PolicyUpdateEnvelope(BaseModel):
    policy: AccessPolicyResponse
    request_id: str


class DocumentAccessRequest(BaseModel):
    operation: DocumentOperation
    device_ref: str | None = Field(default=None, max_length=64)
