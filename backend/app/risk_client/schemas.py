"""Strict Pydantic schemas matching docs/API_CONTRACT.md Sections 2 & 3.

These schemas enforce the Member 1 / Member 2 boundary:
- Metadata and behavioural features ONLY (never document bytes, emails,
  passwords, tokens, or encryption keys).
- Feature names in ProvisionalFeatures are placeholders until Member 2 publishes
  feature_schema_v1.json after inspecting CERT r5.2 files.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _require_utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
        raise ValueError("Timestamps in contract v2.0 must be UTC (Z or +00:00).")
    return value


class DocumentRiskMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    sensitivity: Literal["public", "internal", "confidential", "restricted"]
    operation: Literal["read", "download"]


class ProvisionalFeatures(BaseModel):
    """Illustrative contract placeholder features matching API_CONTRACT.md Section 2."""

    model_config = ConfigDict(extra="forbid")

    daily_login_count: int = Field(ge=0)
    after_hours_activity_count: int = Field(ge=0)
    distinct_devices: int = Field(ge=0)
    recent_download_requests: int = Field(ge=0)
    failed_access_attempts: int = Field(ge=0)
    new_device: bool
    session_duration_minutes: int = Field(ge=0)


class RiskAssessmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    user_id: str  # Pseudonymous employee_code ONLY — never email or name.
    session_id: str
    event_time: datetime
    event_type: str
    document: DocumentRiskMetadata
    features: ProvisionalFeatures


class RiskExplanationItem(BaseModel):
    feature: str
    direction: Literal["increases_anomaly", "decreases_anomaly"]
    contribution: float


class RiskAssessmentResponse(BaseModel):
    request_id: str
    user_id: str
    model_version: str
    feature_schema_version: str
    daily_anomaly_score: float | None = None
    session_anomaly_score: float | None = None
    risk_score: int = Field(ge=0, le=100)
    risk_level: Literal["low", "medium", "high"]
    recommendation: Literal["allow", "step_up", "restrict"]
    reason_codes: list[str] = Field(default_factory=list)
    explanation: list[RiskExplanationItem] = Field(default_factory=list)
    assessed_at: datetime


class RiskHealthResponse(BaseModel):
    status: str
    service: str | None = None
    model_ready: bool = False
    model_version: str | None = None


# ---------------------------------------------------------------------------
# Proposed Contract v2.0 schemas (pending joint review by Member 1 & Member 2)
# ---------------------------------------------------------------------------
# - Legacy v1 classes above remain active in the runtime client until approved.
# - v2 replaces Main API provisional feature aggregates with raw privacy-minimized
#   history windows (`history.daily`, `history.session`) so feature aggregation
#   lives solely in Member 2's Risk Intelligence Service.

RiskEventTypeV2 = Literal[
    "LOGIN_SUCCESS",
    "LOGOUT",
    "SESSION_EXPIRED",
    "document_read_request",
    "document_download_request",
]


class HistoryEventV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(min_length=1)
    event_type: RiskEventTypeV2
    event_time: datetime
    session_id: str = Field(min_length=1, max_length=80)
    device_ref: str = Field(min_length=1, max_length=64)
    document_id: str | None = None
    operation: Literal["read", "download"] | None = None
    outcome: str = Field(min_length=1, max_length=24)
    reason_code: str = Field(min_length=1, max_length=80)

    @field_validator("event_time")
    @classmethod
    def validate_utc(cls, value: datetime) -> datetime:
        return _require_utc_datetime(value)


class HistoryWindowV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window_start: datetime
    window_end: datetime
    events: list[HistoryEventV2]

    @field_validator("window_start", "window_end")
    @classmethod
    def validate_utc(cls, value: datetime) -> datetime:
        return _require_utc_datetime(value)

    @model_validator(mode="after")
    def validate_bounds(self) -> HistoryWindowV2:
        if self.window_end <= self.window_start:
            raise ValueError("window_end must be strictly greater than window_start.")
        return self


class RiskHistoryV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    daily: HistoryWindowV2 | None = None
    session: HistoryWindowV2 | None = None

    @model_validator(mode="after")
    def validate_windows(self) -> RiskHistoryV2:
        if self.daily is not None:
            for evt in self.daily.events:
                if not (self.daily.window_start <= evt.event_time < self.daily.window_end):
                    raise ValueError(
                        "Daily history events must fall within half-open [window_start, window_end)."
                    )
        if self.session is not None:
            events = self.session.events
            if len(events) < 2:
                raise ValueError(
                    "Session history must include at least LOGIN_SUCCESS and a terminal event."
                )
            session_ids = {e.session_id for e in events}
            if len(session_ids) != 1:
                raise ValueError("All events in history.session must share the same session_id.")
            if events[0].event_type != "LOGIN_SUCCESS":
                raise ValueError("First event in history.session must be LOGIN_SUCCESS.")
            if events[-1].event_type not in {"LOGOUT", "SESSION_EXPIRED"}:
                raise ValueError(
                    "Last event in history.session must be LOGOUT or SESSION_EXPIRED."
                )
        return self


class RiskAssessmentRequestV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contract_version: Literal["2.0"]
    request_id: str = Field(min_length=1, max_length=64)
    user_id: str = Field(min_length=1, max_length=64)
    session_id: str = Field(min_length=1, max_length=80)
    event_time: datetime
    event_type: Literal["document_read_request", "document_download_request"]
    document: DocumentRiskMetadata
    history: RiskHistoryV2

    @field_validator("event_time")
    @classmethod
    def validate_utc(cls, value: datetime) -> datetime:
        return _require_utc_datetime(value)


class RiskAssessmentResponseV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contract_version: Literal["2.0"]
    request_id: str = Field(min_length=1, max_length=64)
    user_id: str = Field(min_length=1, max_length=64)
    model_version: str = Field(min_length=1, max_length=80)
    feature_schema_version: str = Field(min_length=1, max_length=40)
    daily_anomaly_score: float | None = None
    session_anomaly_score: float | None = None
    risk_score: int = Field(ge=0, le=100)
    risk_level: Literal["low", "medium", "high"]
    recommendation: Literal["allow", "step_up", "restrict"]
    reason_codes: list[str] = Field(default_factory=list)
    explanation: list[RiskExplanationItem] = Field(default_factory=list)
    assessed_at: datetime

    @field_validator("assessed_at")
    @classmethod
    def validate_utc(cls, value: datetime) -> datetime:
        return _require_utc_datetime(value)
