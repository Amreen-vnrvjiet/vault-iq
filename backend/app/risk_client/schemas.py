"""Strict Pydantic schemas matching docs/API_CONTRACT.md Sections 2 & 3.

These schemas enforce the Member 1 / Member 2 boundary:
- Metadata and behavioural features ONLY (never document bytes, emails,
  passwords, tokens, or encryption keys).
- Feature names in ProvisionalFeatures are placeholders until Member 2 publishes
  feature_schema_v1.json after inspecting CERT r5.2 files.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

IST = ZoneInfo("Asia/Kolkata")
MAX_HISTORY_EVENTS_PER_WINDOW = 5000


def _require_utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
        raise ValueError("Timestamps in contract v2.0 must be UTC (Z or +00:00).")
    return value


def _previous_ist_day_bounds_utc(event_time_utc: datetime) -> tuple[datetime, datetime]:
    local = event_time_utc.astimezone(IST)
    today_start_ist = local.replace(hour=0, minute=0, second=0, microsecond=0)
    prev_start_ist = today_start_ist - timedelta(days=1)
    return prev_start_ist.astimezone(timezone.utc), today_start_ist.astimezone(timezone.utc)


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


class RiskReadinessResponse(BaseModel):
    status: str
    service: str | None = None
    model_ready: bool = False
    ready: bool = False
    contract_version: str | None = None
    model_version: str | None = None
    model_versions: dict[str, str] = Field(default_factory=dict)
    policy_version: str | None = None
    message: str | None = None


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


class RequestContextV2(BaseModel):
    """Server-generated contextual risk signals used to compute P (outside ML model inputs)."""

    model_config = ConfigDict(extra="forbid")

    attempted_action: Literal["read", "download"]
    login_attempts_24h: int | None = Field(default=None, ge=0)
    failed_logins_24h: int | None = Field(default=None, ge=0)
    download_requests_10m: int | None = Field(default=None, ge=0)
    sensitive_requests_10m: int | None = Field(default=None, ge=0)
    denied_requests_10m: int | None = Field(default=None, ge=0)
    new_device: bool | None = None
    after_hours: bool | None = None
    honeyfile_access: bool | None = None


class HistoryWindowV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window_start: datetime
    window_end: datetime
    events: list[HistoryEventV2] = Field(max_length=MAX_HISTORY_EVENTS_PER_WINDOW)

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

    daily: HistoryWindowV2 | None
    session: HistoryWindowV2 | None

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
            login_count = sum(1 for e in events if e.event_type == "LOGIN_SUCCESS")
            terminal_count = sum(
                1 for e in events if e.event_type in {"LOGOUT", "SESSION_EXPIRED"}
            )
            if login_count != 1:
                raise ValueError("history.session must contain exactly one LOGIN_SUCCESS event.")
            if terminal_count != 1:
                raise ValueError("history.session must contain exactly one terminal event.")
            if events[0].event_time != self.session.window_start:
                raise ValueError("First session event timestamp must match window_start.")
            if events[-1].event_time != self.session.window_end:
                raise ValueError("Terminal session event timestamp must match window_end.")
            for prev_evt, cur_evt in zip(events, events[1:]):
                if cur_evt.event_time < prev_evt.event_time:
                    raise ValueError("history.session events must be ordered by event_time.")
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
    context: RequestContextV2
    history: RiskHistoryV2

    @field_validator("event_time")
    @classmethod
    def validate_utc(cls, value: datetime) -> datetime:
        return _require_utc_datetime(value)

    @model_validator(mode="after")
    def validate_windows_relative_to_request(self) -> RiskAssessmentRequestV2:
        if self.history.daily is not None:
            expected_start, expected_end = _previous_ist_day_bounds_utc(self.event_time)
            if (
                self.history.daily.window_start != expected_start
                or self.history.daily.window_end != expected_end
            ):
                raise ValueError(
                    "history.daily must match the exact previous completed IST calendar day "
                    f"[{expected_start.isoformat()}, {expected_end.isoformat()})."
                )
        if self.history.session is not None:
            if self.history.session.window_end > self.event_time:
                raise ValueError("history.session window_end cannot be later than event_time.")
        return self


class RiskAssessmentResponseV2(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    contract_version: Literal["2.0"]
    request_id: str = Field(min_length=1, max_length=64)
    user_id: str = Field(min_length=1, max_length=64)
    model_version: str = Field(min_length=1, max_length=80)
    feature_schema_version: str = Field(min_length=1, max_length=40)
    daily_anomaly_score: float | None = Field(default=None, ge=0.0, le=1.0)
    session_anomaly_score: float | None = Field(default=None, ge=0.0, le=1.0)
    risk_score: float = Field(ge=0.0, le=100.0)
    risk_level: Literal["low", "medium", "high"]
    recommendation: Literal["allow", "step_up", "restrict"]
    reason_codes: list[str] = Field(default_factory=list)
    explanation: list[RiskExplanationItem] = Field(default_factory=list)
    assessed_at: datetime

    @field_validator("assessed_at")
    @classmethod
    def validate_utc(cls, value: datetime) -> datetime:
        return _require_utc_datetime(value)
