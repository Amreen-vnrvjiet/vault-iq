"""Typed HTTP boundary. The engine also validates the shared v2 JSON schemas."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


Operation = Literal["read", "download"]
Count = Annotated[int, Field(ge=0)]
Anomaly = Annotated[float, Field(ge=0, le=1)]


class Document(StrictModel):
    document_id: str
    sensitivity: Literal["public", "internal", "confidential", "restricted"]
    operation: Operation


class Context(StrictModel):
    attempted_action: Operation
    login_attempts_24h: Count | None
    failed_logins_24h: Count | None
    download_requests_10m: Count | None
    sensitive_requests_10m: Count | None
    denied_requests_10m: Count | None
    new_device: bool | None
    after_hours: bool | None
    honeyfile_access: bool | None


class HistoryEvent(StrictModel):
    event_id: str
    event_type: Literal["LOGIN_SUCCESS", "LOGOUT", "SESSION_EXPIRED",
                        "document_read_request", "document_download_request"]
    event_time: str
    session_id: str
    device_ref: str
    document_id: str | None
    operation: Operation | None
    outcome: str
    reason_code: str


class Window(StrictModel):
    window_start: str
    window_end: str
    events: list[HistoryEvent] = Field(max_length=5000)


class History(StrictModel):
    daily: Window | None
    session: Window | None


class AssessmentRequest(StrictModel):
    contract_version: Literal["2.0"]
    request_id: str = Field(min_length=1, max_length=64)
    user_id: str = Field(min_length=1, max_length=64)
    session_id: str = Field(min_length=1, max_length=80)
    event_time: str
    event_type: Literal["document_read_request", "document_download_request"]
    document: Document
    context: Context
    history: History


class Explanation(StrictModel):
    feature: str
    direction: Literal["increases_anomaly", "decreases_anomaly"]
    contribution: float


class AssessmentResponse(StrictModel):
    contract_version: Literal["2.0"]
    request_id: str
    user_id: str
    model_version: str
    feature_schema_version: str
    daily_anomaly_score: Anomaly | None
    session_anomaly_score: Anomaly | None
    risk_score: float = Field(ge=0, le=100)
    risk_level: Literal["low", "medium", "high"]
    recommendation: Literal["allow", "step_up", "restrict"]
    reason_codes: list[str]
    explanation: list[Explanation]
    assessed_at: str
