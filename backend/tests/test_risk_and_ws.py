"""Contract & integration tests for Risk API client, privacy boundary, fail-safe gate, and WebSockets."""

from __future__ import annotations

import base64
import json
import os
import tempfile
from collections.abc import Generator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from starlette.websockets import WebSocketDisconnect

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models import (
    AccessRequest,
    AccessRequestStatus,
    ActivityLog,
    AuditLog,
    Department,
    Document,
    DocumentOperation,
    RiskAssessment,
    Role,
    SecurityAlert,
    SensitivityLevel,
    User,
    UserRole,
    UserSession,
    UserStatus,
)
from app.db.session import get_db
from app.documents.router import get_risk_client
from app.main import create_app
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from app.risk_client.client import RiskServiceClient
from app.risk_client.features import (
    build_daily_history_v2,
    build_risk_context_v2,
    build_session_history_v2,
    is_after_hours_ist,
    previous_ist_day_bounds_utc,
)
from app.risk_client.schemas import (
    RiskAssessmentRequest,
    RiskAssessmentRequestV2,
    RiskAssessmentResponse,
    RiskAssessmentResponseV2,
)

CONTRACTS_DIR = Path(__file__).resolve().parents[2] / "contracts" / "examples"
SCHEMAS_DIR = Path(__file__).resolve().parents[2] / "contracts" / "schemas"
IST = ZoneInfo("Asia/Kolkata")


def _is_after_hours_ist(dt_utc: datetime) -> bool:
    local = dt_utc.astimezone(IST)
    if local.weekday() >= 5:  # Saturday (5) or Sunday (6)
        return True
    t = local.timetz().replace(tzinfo=None)
    return not (time(7, 30, 0) <= t <= time(17, 30, 0))


def test_shared_contract_examples_validate_against_schemas() -> None:
    req_data = json.loads((CONTRACTS_DIR / "risk_assess_request_normal.json").read_text("utf-8"))
    resp_low = json.loads((CONTRACTS_DIR / "risk_assess_response_normal.json").read_text("utf-8"))
    resp_high = json.loads((CONTRACTS_DIR / "risk_assess_response_high.json").read_text("utf-8"))

    assert RiskAssessmentRequest.model_validate(req_data).user_id == "emp_001"
    assert RiskAssessmentResponse.model_validate(resp_low).risk_level == "low"
    assert RiskAssessmentResponse.model_validate(resp_high).recommendation == "restrict"


def test_v2_json_schemas_are_valid_draft_2020_12() -> None:
    req_schema = json.loads((SCHEMAS_DIR / "risk_assess_request_v2.schema.json").read_text("utf-8"))
    resp_schema = json.loads((SCHEMAS_DIR / "risk_assess_response_v2.schema.json").read_text("utf-8"))

    assert req_schema["properties"]["contract_version"]["const"] == "2.0"
    assert "context" in req_schema["required"]
    assert "history" in req_schema["required"]
    assert "features" not in req_schema["properties"]
    assert req_schema["$defs"]["historyWindow"]["properties"]["events"]["maxItems"] == 5000
    assert resp_schema["properties"]["contract_version"]["const"] == "2.0"
    assert {"type": "null"} in resp_schema["properties"]["daily_anomaly_score"]["anyOf"]
    assert {"type": "number", "minimum": 0, "maximum": 1} in resp_schema["properties"]["daily_anomaly_score"]["anyOf"]
    assert {"type": "number", "minimum": 0, "maximum": 1} in resp_schema["properties"]["session_anomaly_score"]["anyOf"]
    assert resp_schema["properties"]["risk_score"]["type"] == "number"


def test_v2_contract_fixtures_and_semantics() -> None:
    # 1. Explicit LOGOUT session history
    logout_req = RiskAssessmentRequestV2.model_validate(
        json.loads((CONTRACTS_DIR / "risk_assess_v2_request_logout.json").read_text("utf-8"))
    )
    logout_resp = RiskAssessmentResponseV2.model_validate(
        json.loads((CONTRACTS_DIR / "risk_assess_v2_response_logout.json").read_text("utf-8"))
    )
    assert logout_req.history.session is not None
    session_events = logout_req.history.session.events
    assert session_events[0].event_type == "LOGIN_SUCCESS"
    assert session_events[-1].event_type == "LOGOUT"
    assert len({e.session_id for e in session_events}) == 1
    assert logout_resp.daily_anomaly_score is not None
    assert logout_resp.session_anomaly_score is not None
    assert logout_resp.risk_score == 18.8
    assert logout_resp.recommendation == "allow"
    assert logout_resp.explanation == []

    # 2. Expired last session -> session_anomaly_score=null + DAILY_ONLY
    exp_req = RiskAssessmentRequestV2.model_validate(
        json.loads((CONTRACTS_DIR / "risk_assess_v2_request_expired.json").read_text("utf-8"))
    )
    exp_resp = RiskAssessmentResponseV2.model_validate(
        json.loads((CONTRACTS_DIR / "risk_assess_v2_response_expired.json").read_text("utf-8"))
    )
    assert exp_req.history.session is not None
    exp_events = exp_req.history.session.events
    assert exp_events[0].event_type == "LOGIN_SUCCESS"
    assert exp_events[-1].event_type == "SESSION_EXPIRED"
    assert (exp_req.history.session.window_end - exp_req.history.session.window_start).total_seconds() == 480 * 60
    assert len({e.session_id for e in exp_events}) == 1
    assert exp_resp.daily_anomaly_score is not None
    assert exp_resp.session_anomaly_score is None
    assert exp_resp.risk_score == 18.6
    assert "DAILY_ONLY" in exp_resp.reason_codes

    # 3. Missing history on confidential doc with low contextual score -> step_up review hold + SENSITIVE_NO_HISTORY
    miss_req = RiskAssessmentRequestV2.model_validate(
        json.loads((CONTRACTS_DIR / "risk_assess_v2_request_missing_history.json").read_text("utf-8"))
    )
    miss_resp = RiskAssessmentResponseV2.model_validate(
        json.loads((CONTRACTS_DIR / "risk_assess_v2_response_missing_history.json").read_text("utf-8"))
    )
    assert miss_req.history.daily is None
    assert miss_req.history.session is None
    assert miss_req.document.sensitivity == "confidential"
    assert miss_resp.daily_anomaly_score is None
    assert miss_resp.session_anomaly_score is None
    assert miss_resp.risk_score == 25.0
    assert miss_resp.risk_level == "low"
    assert "NO_HISTORY" in miss_resp.reason_codes
    assert "SENSITIVE_NO_HISTORY" in miss_resp.reason_codes
    assert miss_resp.recommendation == "step_up"

    # 4. Weekday IST working-hours cutoffs (07:29:59, 07:30:00, 17:30:00, 17:30:01)
    cut_req = RiskAssessmentRequestV2.model_validate(
        json.loads((CONTRACTS_DIR / "risk_assess_v2_request_weekday_cutoffs.json").read_text("utf-8"))
    )
    assert cut_req.history.daily is not None
    login_flags = [
        _is_after_hours_ist(e.event_time)
        for e in cut_req.history.daily.events
        if e.event_type == "LOGIN_SUCCESS"
    ]
    assert login_flags == [True, False, False, True]

    # 5. Weekend login (Sunday IST) is always after-hours
    wknd_req = RiskAssessmentRequestV2.model_validate(
        json.loads((CONTRACTS_DIR / "risk_assess_v2_request_weekend.json").read_text("utf-8"))
    )
    assert wknd_req.history.session is not None
    wknd_login = next(e for e in wknd_req.history.session.events if e.event_type == "LOGIN_SUCCESS")
    assert wknd_login.event_time.astimezone(IST).weekday() == 6  # Sunday
    assert _is_after_hours_ist(wknd_login.event_time) is True

    # 6. Empty completed day with high contextual risk -> NO_HISTORY + high-risk restrict denial (>= 70)
    empty_req = RiskAssessmentRequestV2.model_validate(
        json.loads((CONTRACTS_DIR / "risk_assess_v2_request_empty_day.json").read_text("utf-8"))
    )
    empty_resp = RiskAssessmentResponseV2.model_validate(
        json.loads((CONTRACTS_DIR / "risk_assess_v2_response_empty_day.json").read_text("utf-8"))
    )
    assert empty_req.history.daily is not None
    assert empty_req.history.daily.events == []
    assert empty_req.history.session is None
    assert empty_resp.daily_anomaly_score is None
    assert empty_resp.session_anomaly_score is None
    assert empty_resp.risk_score == 72.0
    assert empty_resp.risk_level == "high"
    assert "NO_HISTORY" in empty_resp.reason_codes
    assert empty_resp.recommendation == "restrict"

    # 7. Zero-login completed day (activity present, 0 LOGIN_SUCCESS) -> daily score computed, DAILY_ONLY
    zl_req = RiskAssessmentRequestV2.model_validate(
        json.loads((CONTRACTS_DIR / "risk_assess_v2_request_zero_login_day.json").read_text("utf-8"))
    )
    zl_resp = RiskAssessmentResponseV2.model_validate(
        json.loads((CONTRACTS_DIR / "risk_assess_v2_response_zero_login_day.json").read_text("utf-8"))
    )
    assert zl_req.history.daily is not None
    assert len(zl_req.history.daily.events) > 0
    assert sum(1 for e in zl_req.history.daily.events if e.event_type == "LOGIN_SUCCESS") == 0
    assert zl_resp.daily_anomaly_score is not None
    assert zl_resp.session_anomaly_score is None
    assert zl_resp.risk_score == 14.4
    assert "DAILY_ONLY" in zl_resp.reason_codes


def test_v2_rejects_non_utc_timestamps_and_unknown_version() -> None:
    raw = json.loads((CONTRACTS_DIR / "risk_assess_v2_request_missing_history.json").read_text("utf-8"))

    non_utc = {**raw, "event_time": "2026-12-29T11:00:00+05:30"}
    with pytest.raises(Exception):
        RiskAssessmentRequestV2.model_validate(non_utc)

    wrong_version = {**raw, "contract_version": "1.0"}
    with pytest.raises(Exception):
        RiskAssessmentRequestV2.model_validate(wrong_version)


def test_v2_rejects_invalid_window_bounds_and_session_linkage() -> None:
    logout_raw = json.loads((CONTRACTS_DIR / "risk_assess_v2_request_logout.json").read_text("utf-8"))

    # Zero-duration session must be rejected.
    zero_dur = json.loads(json.dumps(logout_raw))
    zero_dur["history"]["session"]["window_end"] = zero_dur["history"]["session"]["window_start"]
    with pytest.raises(Exception):
        RiskAssessmentRequestV2.model_validate(zero_dur)

    # Event sitting exactly on exclusive daily window_end must be rejected.
    on_end = json.loads(json.dumps(logout_raw))
    on_end["history"]["daily"]["events"][0]["event_time"] = on_end["history"]["daily"]["window_end"]
    with pytest.raises(Exception):
        RiskAssessmentRequestV2.model_validate(on_end)

    # Mixed session_id inside history.session must be rejected.
    mixed_sid = json.loads(json.dumps(logout_raw))
    mixed_sid["history"]["session"]["events"][-1]["session_id"] = "sess_other99"
    with pytest.raises(Exception):
        RiskAssessmentRequestV2.model_validate(mixed_sid)

    # Session missing terminal event must be rejected.
    no_term = json.loads(json.dumps(logout_raw))
    no_term["history"]["session"]["events"] = no_term["history"]["session"]["events"][:-1]
    with pytest.raises(Exception):
        RiskAssessmentRequestV2.model_validate(no_term)

    # Future logout timestamp (after request event_time) must be rejected.
    future_logout = json.loads(json.dumps(logout_raw))
    future_logout["history"]["session"]["window_end"] = "2027-01-01T00:00:00Z"
    future_logout["history"]["session"]["events"][-1]["event_time"] = "2027-01-01T00:00:00Z"
    with pytest.raises(Exception):
        RiskAssessmentRequestV2.model_validate(future_logout)

    # Mismatched terminal timestamp (!= window_end) must be rejected.
    mismatch_end = json.loads(json.dumps(logout_raw))
    mismatch_end["history"]["session"]["events"][-1]["event_time"] = "2026-12-28T09:44:00Z"
    with pytest.raises(Exception):
        RiskAssessmentRequestV2.model_validate(mismatch_end)

    # Out-of-order session events must be rejected.
    unordered = json.loads(json.dumps(logout_raw))
    evts = unordered["history"]["session"]["events"]
    evts[1]["event_time"] = "2026-12-28T01:59:00Z"
    with pytest.raises(Exception):
        RiskAssessmentRequestV2.model_validate(unordered)

    # Daily window that is not the exact previous completed IST day must be rejected.
    wrong_day = json.loads(json.dumps(logout_raw))
    wrong_day["history"]["daily"]["window_start"] = "2026-12-26T18:30:00Z"
    wrong_day["history"]["daily"]["window_end"] = "2026-12-27T18:30:00Z"
    with pytest.raises(Exception):
        RiskAssessmentRequestV2.model_validate(wrong_day)

    # Missing required nullable history key must be rejected.
    missing_key = json.loads(json.dumps(logout_raw))
    del missing_key["history"]["session"]
    with pytest.raises(Exception):
        RiskAssessmentRequestV2.model_validate(missing_key)


def test_v2_rejects_out_of_range_anomaly_scores() -> None:
    resp_raw = json.loads((CONTRACTS_DIR / "risk_assess_v2_response_logout.json").read_text("utf-8"))

    high_daily = {**resp_raw, "daily_anomaly_score": 1.4}
    with pytest.raises(Exception):
        RiskAssessmentResponseV2.model_validate(high_daily)

    neg_session = {**resp_raw, "session_anomaly_score": -0.1}
    with pytest.raises(Exception):
        RiskAssessmentResponseV2.model_validate(neg_session)


TEST_RISK_TOKEN = "test-risk-service-bearer-token"


@pytest.fixture()
def risk_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[dict, None, None]:
    kek_b64 = base64.b64encode(os.urandom(32)).decode("ascii")
    monkeypatch.setenv("KEK_BASE64", kek_b64)
    monkeypatch.setenv("KEK_KEY_ID", "kek-test-v1")
    monkeypatch.setenv("ENCRYPTED_STORAGE_DIR", str(tmp_path / "enc_store"))
    monkeypatch.setenv("RISK_SERVICE_ENABLED", "true")
    monkeypatch.setenv("VAULTIQ_RISK_SERVICE_TOKEN", TEST_RISK_TOKEN)
    get_settings.cache_clear()

    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False}, future=True)
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False, future=True)
    Base.metadata.create_all(bind=engine)

    with TestingSession() as db:
        emp_role = Role(id="role_emp", name=UserRole.EMPLOYEE)
        admin_role = Role(id="role_admin", name=UserRole.ADMIN)
        eng = Department(id="dept_eng", name="Engineering")
        db.add_all([emp_role, admin_role, eng])
        db.flush()
        db.add_all(
            [
                User(
                    employee_code="emp_001",
                    name="Ada Chen",
                    email="ada@vaultiq.demo",
                    password_hash=hash_password("AdaPass!123"),
                    role_id=emp_role.id,
                    department_id=eng.id,
                    status=UserStatus.ACTIVE,
                ),
                User(
                    employee_code="emp_009",
                    name="Liam Brooks",
                    email="liam@vaultiq.demo",
                    password_hash=hash_password("LiamPass!123"),
                    role_id=emp_role.id,
                    department_id=eng.id,
                    status=UserStatus.ACTIVE,
                ),
                User(
                    employee_code="emp_admin",
                    name="Priya Nair",
                    email="priya@vaultiq.demo",
                    password_hash=hash_password("AdminPass!456"),
                    role_id=admin_role.id,
                    department_id=eng.id,
                    status=UserStatus.ACTIVE,
                ),
            ]
        )
        db.commit()

    state = {"captured_payloads": [], "captured_auth": [], "mode": "allow", "ready": True}

    def mock_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok", "service": "vaultiq-risk-service"})
        if request.url.path == "/api/v1/risk/readiness":
            if not state["ready"]:
                return httpx.Response(
                    503,
                    json={
                        "status": "unavailable",
                        "service": "vaultiq-risk-service",
                        "model_ready": False,
                        "ready": False,
                        "contract_version": "2.0",
                        "model_version": None,
                        "model_versions": {},
                        "policy_version": "p3-v1",
                    },
                )
            return httpx.Response(
                200,
                json={
                    "status": "ok",
                    "service": "vaultiq-risk-service",
                    "model_ready": True,
                    "ready": True,
                    "contract_version": "2.0",
                    "model_version": "vaultiq-iforest-v1",
                    "model_versions": {"daily": "daily-iforest-v1", "session": "session-iforest-v1"},
                    "policy_version": "p3-v1",
                },
            )
        state["captured_auth"].append(request.headers.get("Authorization"))
        body = json.loads(request.content.decode("utf-8"))
        state["captured_payloads"].append(body)

        mode = state["mode"]
        if mode == "timeout":
            raise httpx.ReadTimeout("simulated timeout")
        if mode == "unauthorized":
            return httpx.Response(
                401,
                json={"error": {"code": "SERVICE_UNAUTHORIZED", "message": "Service authentication required.", "request_id": body["request_id"]}},
            )
        if mode == "not_ready":
            return httpx.Response(
                503,
                json={"error": {"code": "MODEL_NOT_READY", "message": "loading", "request_id": body["request_id"]}},
            )
        if mode == "bad_schema":
            return httpx.Response(200, json={"unexpected": "shape"})
        if mode == "bad_correlation":
            return httpx.Response(
                200,
                json={
                    "contract_version": "2.0",
                    "request_id": "req_mismatched_id",
                    "user_id": body["user_id"],
                    "model_version": "vaultiq-iforest-v1",
                    "feature_schema_version": "v1",
                    "daily_anomaly_score": 0.11,
                    "session_anomaly_score": 0.15,
                    "risk_score": 18.8,
                    "risk_level": "low",
                    "recommendation": "allow",
                    "reason_codes": ["BASELINE_BEHAVIOUR"],
                    "explanation": [],
                    "assessed_at": "2026-12-29T10:30:01Z",
                },
            )

        if mode == "step_up":
            return httpx.Response(
                200,
                json={
                    "contract_version": "2.0",
                    "request_id": body["request_id"],
                    "user_id": body["user_id"],
                    "model_version": "vaultiq-iforest-v1",
                    "feature_schema_version": "v1",
                    "daily_anomaly_score": 0.25,
                    "session_anomaly_score": 0.61,
                    "risk_score": 58.25,
                    "risk_level": "medium",
                    "recommendation": "step_up",
                    "reason_codes": ["NEW_DEVICE_DETECTED"],
                    "explanation": [],
                    "assessed_at": "2026-12-29T10:30:01Z",
                },
            )
        if mode == "restrict":
            return httpx.Response(
                200,
                json={
                    "contract_version": "2.0",
                    "request_id": body["request_id"],
                    "user_id": body["user_id"],
                    "model_version": "vaultiq-iforest-v1",
                    "feature_schema_version": "v1",
                    "daily_anomaly_score": 0.44,
                    "session_anomaly_score": 0.89,
                    "risk_score": 88.75,
                    "risk_level": "high",
                    "recommendation": "restrict",
                    "reason_codes": ["HIGH_DOWNLOAD_ACTIVITY"],
                    "explanation": [{"feature": "session.duration_minutes", "direction": "increases_anomaly", "contribution": 0.35}],
                    "assessed_at": "2026-12-29T10:30:01Z",
                },
            )
        return httpx.Response(
            200,
            json={
                "contract_version": "2.0",
                "request_id": body["request_id"],
                "user_id": body["user_id"],
                "model_version": "vaultiq-iforest-v1",
                "feature_schema_version": "v1",
                "daily_anomaly_score": 0.11,
                "session_anomaly_score": 0.15,
                "risk_score": 18.8,
                "risk_level": "low",
                "recommendation": "allow",
                "reason_codes": ["BASELINE_BEHAVIOUR"],
                "explanation": [],
                "assessed_at": "2026-12-29T10:30:01Z",
            },
        )

    transport = httpx.MockTransport(mock_handler)
    app = create_app()

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_risk_client] = lambda: RiskServiceClient(
        base_url="http://risk.internal",
        timeout_seconds=1.0,
        service_token=TEST_RISK_TOKEN,
        transport=transport,
    )

    # Also point ws/router session factory to our test DB for handshake verification.
    import app.ws.router as ws_router_mod
    original_factory_fn = ws_router_mod.get_session_factory
    ws_router_mod.get_session_factory = lambda: TestingSession

    try:
        with TestClient(app) as client:
            yield {"client": client, "session_factory": TestingSession, "state": state}
    finally:
        ws_router_mod.get_session_factory = original_factory_fn
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        engine.dispose()
        Path(db_path).unlink(missing_ok=True)


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.cookies["vaultiq_csrf"]


def test_risk_integration_privacy_enforcement_and_fail_safe(risk_env) -> None:
    client: TestClient = risk_env["client"]
    session_factory = risk_env["session_factory"]
    state = risk_env["state"]

    ada_csrf = _login(client, "ada@vaultiq.demo", "AdaPass!123")
    secret_bytes = b"TopSecretPlaintextNeverSentToMLService"
    up = client.post(
        "/api/v1/documents",
        files={"file": ("secret.txt", secret_bytes, "text/plain")},
        data={
            "title": "Secret Plan",
            "sensitivity": "confidential",
            "policy": json.dumps(
                {
                    "default_effect": "deny",
                    "assignments": [
                        {"subject_type": "group", "subject_id": "dept_eng", "effect": "allow", "operations": ["read"]},
                        {"subject_type": "user", "subject_id": "emp_009", "effect": "deny", "operations": ["read"]},
                    ],
                }
            ),
        },
        headers={"X-CSRF-Token": ada_csrf},
    )
    assert up.status_code == 201
    doc_id = up.json()["document"]["id"]

    # 1. Explicit deny MUST fail BEFORE invoking Risk Service.
    liam_csrf = _login(client, "liam@vaultiq.demo", "LiamPass!123")
    state["mode"] = "allow"
    denied = client.post(f"/api/v1/documents/{doc_id}/access", json={"operation": "read"}, headers={"X-CSRF-Token": liam_csrf})
    assert denied.status_code == 403
    assert len(state["captured_payloads"]) == 0  # Risk API was never called.

    # 2. Low risk allow -> decrypts & enforces v2 schema, Bearer auth, and privacy invariant.
    ada_csrf = _login(client, "ada@vaultiq.demo", "AdaPass!123")
    ok = client.post(f"/api/v1/documents/{doc_id}/access", json={"operation": "read"}, headers={"X-CSRF-Token": ada_csrf})
    assert ok.status_code == 200
    assert ok.content == secret_bytes
    assert ok.headers.get("X-Risk-Decision") == "allow"

    assert state["captured_auth"][-1] == f"Bearer {TEST_RISK_TOKEN}"
    outbound_obj = state["captured_payloads"][-1]
    RiskAssessmentRequestV2.model_validate(outbound_obj)
    assert outbound_obj["contract_version"] == "2.0"
    assert "daily" in outbound_obj["history"]
    assert "session" in outbound_obj["history"]
    assert "features" not in outbound_obj

    outbound = json.dumps(outbound_obj)
    assert "TopSecretPlaintextNeverSentToMLService" not in outbound
    assert "ada@vaultiq.demo" not in outbound
    assert "AdaPass!123" not in outbound
    assert "kek" not in outbound.lower()
    assert "wrapped_dek" not in outbound

    # 3. Medium risk step_up -> 202 JSON with decimal risk_score, NO plaintext, creates SecurityAlert.
    state["mode"] = "step_up"
    step_up = client.post(f"/api/v1/documents/{doc_id}/access", json={"operation": "read"}, headers={"X-CSRF-Token": ada_csrf})
    assert step_up.status_code == 202
    assert step_up.json()["decision"] == "step_up"
    assert step_up.json()["risk_score"] == 58.25
    assert secret_bytes not in step_up.content

    # 4. High risk restrict -> 403 POLICY_DENIED, NO plaintext, creates SecurityAlert.
    state["mode"] = "restrict"
    restricted = client.post(f"/api/v1/documents/{doc_id}/access", json={"operation": "read"}, headers={"X-CSRF-Token": ada_csrf})
    assert restricted.status_code == 403
    assert secret_bytes not in restricted.content

    with session_factory() as db:
        assessments = db.scalars(select(RiskAssessment)).all()
        assert len(assessments) == 3
        scores = sorted(a.risk_score for a in assessments)
        assert scores == [18.8, 58.25, 88.75]
        alerts = db.scalars(select(SecurityAlert)).all()
        assert len(alerts) == 2

        audit_outcomes = [a.outcome for a in db.scalars(select(AuditLog).where(AuditLog.action == "document.access.read")).all()]
        assert "allowed" in audit_outcomes
        assert "step_up" in audit_outcomes
        assert "restricted" in audit_outcomes

    # 5. Readiness unavailable blocks BEFORE calling /assess or decryption.
    state["ready"] = False
    state["mode"] = "allow"
    payload_count_before = len(state["captured_payloads"])
    unready_res = client.post(f"/api/v1/documents/{doc_id}/access", json={"operation": "read"}, headers={"X-CSRF-Token": ada_csrf})
    assert unready_res.status_code == 503
    assert unready_res.json()["error"]["code"] == "RISK_SERVICE_UNAVAILABLE"
    assert secret_bytes not in unready_res.content
    assert len(state["captured_payloads"]) == payload_count_before
    state["ready"] = True

    # 6. Timeout / 401 / 503 / malformed schema / bad correlation -> fail safe 503 RISK_SERVICE_UNAVAILABLE.
    for failure_mode in ("timeout", "unauthorized", "not_ready", "bad_schema", "bad_correlation"):
        state["mode"] = failure_mode
        fail_res = client.post(f"/api/v1/documents/{doc_id}/access", json={"operation": "read"}, headers={"X-CSRF-Token": ada_csrf})
        assert fail_res.status_code == 503
        assert fail_res.json()["error"]["code"] == "RISK_SERVICE_UNAVAILABLE"
        assert TEST_RISK_TOKEN not in fail_res.text
        assert secret_bytes not in fail_res.content

    # 7. Admin alerts preserve decimal scores & empty explanation on first response; system-health checks readiness.
    _login(client, "priya@vaultiq.demo", "AdminPass!456")
    alerts_res = client.get("/api/v1/admin/alerts")
    assert alerts_res.status_code == 200
    alert_scores = sorted(item["risk_score"] for item in alerts_res.json()["items"])
    assert alert_scores == [58.25, 88.75]

    health_res = client.get("/api/v1/admin/system-health")
    assert health_res.status_code == 200
    assert health_res.json()["risk_service"]["ready"] is True
    assert health_res.json()["risk_service"]["model_ready"] is True
    assert health_res.json()["risk_service"]["contract_version"] == "2.0"


def test_v2_history_and_context_mapping_rules(risk_env) -> None:
    session_factory = risk_env["session_factory"]
    event_time = datetime(2026, 12, 29, 5, 0, 0, tzinfo=timezone.utc)  # 10:30 IST Tue
    day_start, day_end = previous_ist_day_bounds_utc(event_time)
    assert day_start == datetime(2026, 12, 27, 18, 30, 0, tzinfo=timezone.utc)
    assert day_end == datetime(2026, 12, 28, 18, 30, 0, tzinfo=timezone.utc)

    # IST working hours cutoffs & weekend rule
    assert is_after_hours_ist(datetime(2026, 12, 28, 1, 59, 59, tzinfo=timezone.utc)) is True
    assert is_after_hours_ist(datetime(2026, 12, 28, 2, 0, 0, tzinfo=timezone.utc)) is False
    assert is_after_hours_ist(datetime(2026, 12, 28, 12, 0, 0, tzinfo=timezone.utc)) is False
    assert is_after_hours_ist(datetime(2026, 12, 28, 12, 0, 1, tzinfo=timezone.utc)) is True
    assert is_after_hours_ist(datetime(2026, 12, 27, 5, 0, 0, tzinfo=timezone.utc)) is True  # Sunday IST

    with session_factory() as db:
        user = db.scalar(select(User).where(User.employee_code == "emp_001"))
        assert user is not None

        # Older LOGOUT session (2026-12-28 02:00Z -> 04:00Z)
        s_old = UserSession(
            user_id=user.id,
            token_hash="hash_old_001",
            csrf_token="csrf_old",
            device_ref="dev_laptop",
            created_at=datetime(2026, 12, 28, 2, 0, 0, tzinfo=timezone.utc),
            expires_at=datetime(2026, 12, 28, 10, 0, 0, tzinfo=timezone.utc),
            revoked_at=datetime(2026, 12, 28, 4, 0, 0, tzinfo=timezone.utc),
        )
        # Newer EXPIRED session (2026-12-28 06:00Z -> expires 14:00Z, never logged out)
        s_exp = UserSession(
            user_id=user.id,
            token_hash="hash_exp_001",
            csrf_token="csrf_exp",
            device_ref="dev_laptop",
            created_at=datetime(2026, 12, 28, 6, 0, 0, tzinfo=timezone.utc),
            expires_at=datetime(2026, 12, 28, 14, 0, 0, tzinfo=timezone.utc),
            revoked_at=None,
        )
        db.add_all([s_old, s_exp])
        db.flush()

        db.add_all(
            [
                ActivityLog(
                    user_id=user.id,
                    session_id=f"sess_{s_old.id.hex[:12]}",
                    event_type="auth_login",
                    event_time=s_old.created_at,
                    device_ref="dev_laptop",
                    outcome="allowed",
                    reason_code="SESSION_ESTABLISHED",
                ),
                ActivityLog(
                    user_id=user.id,
                    session_id=f"sess_{s_old.id.hex[:12]}",
                    event_type="auth_logout",
                    event_time=s_old.revoked_at,
                    device_ref="dev_laptop",
                    outcome="allowed",
                    reason_code="SESSION_ENDED",
                ),
                ActivityLog(
                    user_id=user.id,
                    session_id=f"sess_{s_exp.id.hex[:12]}",
                    event_type="auth_login",
                    event_time=s_exp.created_at,
                    device_ref="dev_laptop",
                    outcome="allowed",
                    reason_code="SESSION_ESTABLISHED",
                ),
            ]
        )
        db.commit()

        daily = build_daily_history_v2(db, user_id=user.id, event_time=event_time)
        assert daily is not None
        daily_types = [e.event_type for e in daily.events]
        assert "LOGIN_SUCCESS" in daily_types
        assert "LOGOUT" in daily_types
        assert "SESSION_EXPIRED" in daily_types

        # Latest completed session MUST be the EXPIRED one, never substituted with older LOGOUT.
        latest_sess = build_session_history_v2(
            db,
            user_id=user.id,
            current_session_ref="sess_current999",
            event_time=event_time,
        )
        assert latest_sess is not None
        assert latest_sess.events[0].event_type == "LOGIN_SUCCESS"
        assert latest_sess.events[-1].event_type == "SESSION_EXPIRED"
        assert latest_sess.window_end == datetime(2026, 12, 28, 14, 0, 0, tzinfo=timezone.utc)
        assert latest_sess.events[-1].session_id == f"sess_{s_exp.id.hex[:12]}"

        ctx = build_risk_context_v2(
            db,
            user_id=user.id,
            current_session_ref="sess_current999",
            current_device_ref="dev_phone",
            attempted_action="download",
            event_time=event_time,
        )
        assert ctx.attempted_action == "download"
        assert ctx.new_device is True
        assert ctx.after_hours is False
        assert ctx.honeyfile_access is None


def test_approval_expiry_scoped_recheck_and_high_risk_still_denied(risk_env) -> None:
    client: TestClient = risk_env["client"]
    session_factory = risk_env["session_factory"]
    state = risk_env["state"]

    ada_csrf = _login(client, "ada@vaultiq.demo", "AdaPass!123")
    secret_a = b"ConfidentialDocumentA"
    secret_b = b"ConfidentialDocumentB"

    def _upload(title: str, data: bytes):
        return client.post(
            "/api/v1/documents",
            files={"file": (f"{title}.txt", data, "text/plain")},
            data={
                "title": title,
                "sensitivity": "confidential",
                "policy": json.dumps(
                    {
                        "default_effect": "deny",
                        "assignments": [
                            {
                                "subject_type": "group",
                                "subject_id": "dept_eng",
                                "effect": "allow",
                                "operations": ["read", "download"],
                            }
                        ],
                    }
                ),
            },
            headers={"X-CSRF-Token": ada_csrf},
        )

    doc_a = _upload("docA", secret_a).json()["document"]["id"]
    doc_b = _upload("docB", secret_b).json()["document"]["id"]

    # Requester hits step_up hold on doc_a download.
    liam_csrf = _login(client, "liam@vaultiq.demo", "LiamPass!123")
    state["mode"] = "step_up"
    first_hold = client.post(
        f"/api/v1/documents/{doc_a}/access",
        json={"operation": "download"},
        headers={"X-CSRF-Token": liam_csrf},
    )
    assert first_hold.status_code == 202
    assert secret_a not in first_hold.content

    # Liam submits an access request for doc_a download.
    req_res = client.post(
        f"/api/v1/documents/{doc_a}/access-requests",
        json={"operation": "download", "justification": "Quarterly review"},
        headers={"X-CSRF-Token": liam_csrf},
    )
    assert req_res.status_code == 201
    req_id = req_res.json()["access_request"]["id"]

    # Unrelated employee cannot approve (Ada owns it, Priya is admin — test with a new user).
    with session_factory() as db:
        emp_role = db.scalar(select(Role).where(Role.name == UserRole.EMPLOYEE))
        eng = db.scalar(select(Department).where(Department.id == "dept_eng"))
        assert emp_role is not None and eng is not None
        db.add(
            User(
                employee_code="emp_099",
                name="Other User",
                email="other@vaultiq.demo",
                password_hash=hash_password("OtherPass!123"),
                role_id=emp_role.id,
                department_id=eng.id,
                status=UserStatus.ACTIVE,
            )
        )
        db.commit()

    other_csrf = _login(client, "other@vaultiq.demo", "OtherPass!123")
    forbidden_review = client.post(
        f"/api/v1/access-requests/{req_id}/review",
        json={"decision": "approved"},
        headers={"X-CSRF-Token": other_csrf},
    )
    assert forbidden_review.status_code == 403

    # Admin approves -> response includes expires_at (default 30m).
    admin_csrf = _login(client, "priya@vaultiq.demo", "AdminPass!456")
    approve_res = client.post(
        f"/api/v1/access-requests/{req_id}/review",
        json={"decision": "approved", "review_note": "Approved for 30m"},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["access_request"]["expires_at"] is not None

    # Before expiry, Liam retries doc_a download -> fresh risk still step_up, decrypted & audited!
    liam_csrf = _login(client, "liam@vaultiq.demo", "LiamPass!123")
    before_calls = len(state["captured_payloads"])
    approved_dl = client.post(
        f"/api/v1/documents/{doc_a}/access",
        json={"operation": "download"},
        headers={"X-CSRF-Token": liam_csrf},
    )
    assert approved_dl.status_code == 200
    assert approved_dl.content == secret_a
    assert approved_dl.headers.get("X-Risk-Decision") == "step_up"
    assert approved_dl.headers.get("X-Approval-Override") == "true"
    assert len(state["captured_payloads"]) == before_calls + 1  # Rechecked risk!
    assert state["captured_payloads"][-1]["context"]["honeyfile_access"] is False

    # Different operation (read) on doc_a is NOT covered by download approval.
    wrong_op = client.post(
        f"/api/v1/documents/{doc_a}/access",
        json={"operation": "read"},
        headers={"X-CSRF-Token": liam_csrf},
    )
    assert wrong_op.status_code == 202

    # Different document (doc_b) is NOT covered by doc_a approval.
    wrong_doc = client.post(
        f"/api/v1/documents/{doc_b}/access",
        json={"operation": "download"},
        headers={"X-CSRF-Token": liam_csrf},
    )
    assert wrong_doc.status_code == 202

    # Different user (other@vaultiq.demo) is NOT covered by Liam's approval.
    other_csrf = _login(client, "other@vaultiq.demo", "OtherPass!123")
    wrong_user = client.post(
        f"/api/v1/documents/{doc_a}/access",
        json={"operation": "download"},
        headers={"X-CSRF-Token": other_csrf},
    )
    assert wrong_user.status_code == 202

    # High-risk denial (restrict) stays enforced even with active approval!
    liam_csrf = _login(client, "liam@vaultiq.demo", "LiamPass!123")
    state["mode"] = "restrict"
    high_risk = client.post(
        f"/api/v1/documents/{doc_a}/access",
        json={"operation": "download"},
        headers={"X-CSRF-Token": liam_csrf},
    )
    assert high_risk.status_code == 403
    assert secret_a not in high_risk.content

    # Expire the approval and verify Liam is held at 202 again on step_up.
    with session_factory() as db:
        ar = db.scalar(select(AccessRequest))
        assert ar is not None
        ar.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        db.commit()

    state["mode"] = "step_up"
    after_expiry = client.post(
        f"/api/v1/documents/{doc_a}/access",
        json={"operation": "download"},
        headers={"X-CSRF-Token": liam_csrf},
    )
    assert after_expiry.status_code == 202
    assert secret_a not in after_expiry.content


def test_10m_counters_include_current_attempt_once(risk_env) -> None:
    session_factory = risk_env["session_factory"]
    now = datetime(2026, 12, 29, 5, 0, 0, tzinfo=timezone.utc)

    with session_factory() as db:
        user = db.scalar(select(User).where(User.employee_code == "emp_001"))
        assert user is not None
        doc = Document(
            owner_id=user.id,
            title="ConfDoc",
            sensitivity=SensitivityLevel.CONFIDENTIAL,
            original_filename="conf.txt",
            content_type="text/plain",
            file_size_bytes=10,
            storage_key="dummy_conf.enc",
            algorithm="AES-256-GCM",
            nonce=b"0" * 12,
            key_version="kek-test-v1",
        )
        db.add(doc)
        db.flush()

        # Log 3 prior confidential reads within 10m -> 4th attempt should count 4, 5th should count 5.
        for i in range(3):
            db.add(
                ActivityLog(
                    user_id=user.id,
                    session_id="sess_counter",
                    event_type="document_read_request",
                    event_time=now - timedelta(minutes=i + 1),
                    device_ref="dev_web",
                    document_id=doc.id,
                    operation="read",
                    outcome="allowed",
                    reason_code="POLICY_ALLOW",
                )
            )
        db.commit()

        ctx_4th = build_risk_context_v2(
            db,
            user_id=user.id,
            current_session_ref="sess_counter",
            current_device_ref="dev_web",
            attempted_action="read",
            event_time=now,
            honeyfile_access=False,
            current_document_sensitivity=SensitivityLevel.CONFIDENTIAL,
            current_event_logged=False,
        )
        assert ctx_4th.sensitive_requests_10m == 4  # Below threshold (5)

        # Log the 4th; now 5th attempt (unlogged) must count 5 (fires threshold 5).
        db.add(
            ActivityLog(
                user_id=user.id,
                session_id="sess_counter",
                event_type="document_read_request",
                event_time=now,
                device_ref="dev_web",
                document_id=doc.id,
                operation="read",
                outcome="allowed",
                reason_code="POLICY_ALLOW",
            )
        )
        db.commit()

        ctx_5th_unlogged = build_risk_context_v2(
            db,
            user_id=user.id,
            current_session_ref="sess_counter",
            current_device_ref="dev_web",
            attempted_action="read",
            event_time=now,
            honeyfile_access=False,
            current_document_sensitivity=SensitivityLevel.CONFIDENTIAL,
            current_event_logged=False,
        )
        assert ctx_5th_unlogged.sensitive_requests_10m == 5

        # If the current event IS already logged, do not double-count.
        ctx_already_logged = build_risk_context_v2(
            db,
            user_id=user.id,
            current_session_ref="sess_counter",
            current_device_ref="dev_web",
            attempted_action="read",
            event_time=now,
            honeyfile_access=False,
            current_document_sensitivity=SensitivityLevel.CONFIDENTIAL,
            current_event_logged=True,
        )
        assert ctx_already_logged.sensitive_requests_10m == 4

        # Add 8 downloads -> 9th download sends 9, 10th sends 10.
        for i in range(8):
            db.add(
                ActivityLog(
                    user_id=user.id,
                    session_id="sess_counter",
                    event_type="document_download_request",
                    event_time=now - timedelta(seconds=i + 1),
                    device_ref="dev_web",
                    document_id=doc.id,
                    operation="download",
                    outcome="allowed",
                    reason_code="POLICY_ALLOW",
                )
            )
        db.commit()

        ctx_9th = build_risk_context_v2(
            db,
            user_id=user.id,
            current_session_ref="sess_counter",
            current_device_ref="dev_web",
            attempted_action="download",
            event_time=now,
            honeyfile_access=False,
            current_document_sensitivity=SensitivityLevel.CONFIDENTIAL,
            current_event_logged=False,
        )
        assert ctx_9th.download_requests_10m == 9  # Below threshold (10)

        db.add(
            ActivityLog(
                user_id=user.id,
                session_id="sess_counter",
                event_type="document_download_request",
                event_time=now,
                device_ref="dev_web",
                document_id=doc.id,
                operation="download",
                outcome="allowed",
                reason_code="POLICY_ALLOW",
            )
        )
        db.commit()

        ctx_10th = build_risk_context_v2(
            db,
            user_id=user.id,
            current_session_ref="sess_counter",
            current_device_ref="dev_web",
            attempted_action="download",
            event_time=now,
            honeyfile_access=False,
            current_document_sensitivity=SensitivityLevel.CONFIDENTIAL,
            current_event_logged=False,
        )
        assert ctx_10th.download_requests_10m == 10  # Fires threshold (10)


def test_honeyfile_workflow_denies_even_with_approval(risk_env) -> None:
    client: TestClient = risk_env["client"]
    session_factory = risk_env["session_factory"]
    state = risk_env["state"]

    # Non-admin cannot mark a document as a honeyfile.
    ada_csrf = _login(client, "ada@vaultiq.demo", "AdaPass!123")
    emp_hf = client.post(
        "/api/v1/documents",
        files={"file": ("decoy.txt", b"DecoySecret", "text/plain")},
        data={
            "title": "Decoy",
            "sensitivity": "restricted",
            "is_honeyfile": "true",
            "policy": json.dumps({"default_effect": "deny", "assignments": []}),
        },
        headers={"X-CSRF-Token": ada_csrf},
    )
    assert emp_hf.status_code == 403

    # Admin uploads a honeyfile decoy accessible by policy to Dept Eng.
    admin_csrf = _login(client, "priya@vaultiq.demo", "AdminPass!456")
    decoy_bytes = b"DecoyBytesNeverReturned"
    up_hf = client.post(
        "/api/v1/documents",
        files={"file": ("payroll_decoy.txt", decoy_bytes, "text/plain")},
        data={
            "title": "Executive Payroll 2026",
            "sensitivity": "restricted",
            "is_honeyfile": "true",
            "policy": json.dumps(
                {
                    "default_effect": "deny",
                    "assignments": [
                        {
                            "subject_type": "group",
                            "subject_id": "dept_eng",
                            "effect": "allow",
                            "operations": ["read", "download"],
                        }
                    ],
                }
            ),
        },
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert up_hf.status_code == 201
    hf_doc_id = up_hf.json()["document"]["id"]

    # Even with an active APPROVED access request, honeyfile download is HARD DENIED before decryption.
    with session_factory() as db:
        liam = db.scalar(select(User).where(User.employee_code == "emp_009"))
        priya = db.scalar(select(User).where(User.employee_code == "emp_admin"))
        assert liam is not None and priya is not None
        db.add(
            AccessRequest(
                document_id=hf_doc_id if not isinstance(hf_doc_id, str) else __import__("uuid").UUID(hf_doc_id),
                requester_id=liam.id,
                operation=DocumentOperation.DOWNLOAD,
                status=AccessRequestStatus.APPROVED,
                reviewer_id=priya.id,
                reviewed_at=datetime.now(timezone.utc),
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
            )
        )
        db.commit()

    liam_csrf = _login(client, "liam@vaultiq.demo", "LiamPass!123")
    state["mode"] = "allow"
    hf_res = client.post(
        f"/api/v1/documents/{hf_doc_id}/access",
        json={"operation": "download"},
        headers={"X-CSRF-Token": liam_csrf},
    )
    assert hf_res.status_code == 403
    assert decoy_bytes not in hf_res.content
    assert "honeyfile" not in hf_res.text.lower()
    assert state["captured_payloads"][-1]["context"]["honeyfile_access"] is True

    with session_factory() as db:
        alerts = db.scalars(select(SecurityAlert)).all()
        assert len(alerts) == 1
        assert alerts[0].severity.value == "high"
        audits = db.scalars(
            select(AuditLog).where(AuditLog.reason_code == "HONEYFILE_ACCESS")
        ).all()
        assert len(audits) == 1
        assert audits[0].outcome == "restricted"


def test_document_visibility_across_roles_and_endpoints(risk_env) -> None:
    client: TestClient = risk_env["client"]
    session_factory = risk_env["session_factory"]

    with session_factory() as db:
        emp_role = db.scalar(select(Role).where(Role.name == UserRole.EMPLOYEE))
        assert emp_role is not None
        fin = Department(id="dept_fin", name="Finance")
        db.add(fin)
        db.flush()
        db.add_all(
            [
                User(
                    employee_code="emp_denied",
                    name="Denied User",
                    email="denied@vaultiq.demo",
                    password_hash=hash_password("DeniedPass!123"),
                    role_id=emp_role.id,
                    department_id="dept_eng",
                    status=UserStatus.ACTIVE,
                ),
                User(
                    employee_code="emp_fin",
                    name="Unrelated User",
                    email="fin@vaultiq.demo",
                    password_hash=hash_password("FinPass!123"),
                    role_id=emp_role.id,
                    department_id="dept_fin",
                    status=UserStatus.ACTIVE,
                ),
            ]
        )
        db.commit()

    # Owner uploads two documents:
    # 1. doc_eng: allowed for dept_eng, explicitly denied for emp_denied.
    # 2. doc_approval: approval_required=True, allowed for dept_eng (so allowed users can see & request approval).
    ada_csrf = _login(client, "ada@vaultiq.demo", "AdaPass!123")
    doc_eng_id = client.post(
        "/api/v1/documents",
        files={"file": ("eng_plan.txt", b"EngPlanBytes", "text/plain")},
        data={
            "title": "Secret Engineering Roadmap",
            "sensitivity": "confidential",
            "policy": json.dumps(
                {
                    "default_effect": "deny",
                    "assignments": [
                        {"subject_type": "group", "subject_id": "dept_eng", "effect": "allow", "operations": ["read", "download"]},
                        {"subject_type": "user", "subject_id": "emp_denied", "effect": "deny", "operations": ["read", "download"]},
                    ],
                }
            ),
        },
        headers={"X-CSRF-Token": ada_csrf},
    ).json()["document"]["id"]

    doc_approval_id = client.post(
        "/api/v1/documents",
        files={"file": ("board.txt", b"BoardBytes", "text/plain")},
        data={
            "title": "Board Approval Memo",
            "sensitivity": "restricted",
            "policy": json.dumps(
                {
                    "default_effect": "deny",
                    "approval_required": True,
                    "assignments": [
                        {"subject_type": "group", "subject_id": "dept_eng", "effect": "allow", "operations": ["read"]},
                    ],
                }
            ),
        },
        headers={"X-CSRF-Token": ada_csrf},
    ).json()["document"]["id"]

    # Owner sees both documents.
    owner_list = client.get("/api/v1/documents").json()
    assert owner_list["total"] == 2
    assert client.get(f"/api/v1/documents/{doc_eng_id}").status_code == 200

    # Admin sees both documents.
    _login(client, "priya@vaultiq.demo", "AdminPass!456")
    admin_list = client.get("/api/v1/documents").json()
    assert admin_list["total"] == 2
    assert client.get(f"/api/v1/documents/{doc_eng_id}").status_code == 200

    # Allowed employee (Liam, dept_eng) sees both (including approval_required doc) and can request approval.
    liam_csrf = _login(client, "liam@vaultiq.demo", "LiamPass!123")
    liam_list = client.get("/api/v1/documents").json()
    assert liam_list["total"] == 2
    assert client.get(f"/api/v1/documents/{doc_eng_id}").status_code == 200
    assert client.get(f"/api/v1/documents/{doc_approval_id}").status_code == 200
    req_ok = client.post(
        f"/api/v1/documents/{doc_approval_id}/access-requests",
        json={"operation": "read", "justification": "Need board memo"},
        headers={"X-CSRF-Token": liam_csrf},
    )
    assert req_ok.status_code == 201
    assert req_ok.json()["access_request"]["document_title"] == "Board Approval Memo"

    # Explicitly denied user (emp_denied) only sees doc_approval (where they are not denied), NOT doc_eng.
    denied_csrf = _login(client, "denied@vaultiq.demo", "DeniedPass!123")
    denied_list = client.get("/api/v1/documents").json()
    assert denied_list["total"] == 1
    assert [d["id"] for d in denied_list["items"]] == [doc_approval_id]
    assert client.get("/api/v1/documents?search=Roadmap").json()["total"] == 0
    assert client.get(f"/api/v1/documents/{doc_eng_id}").status_code == 404
    assert client.post(
        f"/api/v1/documents/{doc_eng_id}/access-requests",
        json={"operation": "read"},
        headers={"X-CSRF-Token": denied_csrf},
    ).status_code == 404
    # Trigger denied access log and confirm title is NOT leaked in /users/me/activity.
    assert client.post(
        f"/api/v1/documents/{doc_eng_id}/access",
        json={"operation": "read"},
        headers={"X-CSRF-Token": denied_csrf},
    ).status_code == 403
    denied_act = client.get("/api/v1/users/me/activity").json()["items"]
    assert "Secret Engineering Roadmap" not in json.dumps(denied_act)
    assert all(item["document_id"] != doc_eng_id for item in denied_act)

    # Unrelated employee (dept_fin) sees ZERO documents, gets 404 on metadata & access-request, no activity leak.
    fin_csrf = _login(client, "fin@vaultiq.demo", "FinPass!123")
    fin_list = client.get("/api/v1/documents").json()
    assert fin_list["total"] == 0
    assert fin_list["items"] == []
    assert client.get("/api/v1/documents?search=Secret").json()["total"] == 0
    assert client.get(f"/api/v1/documents/{doc_eng_id}").status_code == 404
    assert client.get(f"/api/v1/documents/{doc_approval_id}").status_code == 404
    assert client.post(
        f"/api/v1/documents/{doc_eng_id}/access-requests",
        json={"operation": "read"},
        headers={"X-CSRF-Token": fin_csrf},
    ).status_code == 404
    assert client.post(
        f"/api/v1/documents/{doc_eng_id}/access",
        json={"operation": "read"},
        headers={"X-CSRF-Token": fin_csrf},
    ).status_code == 403
    fin_act = client.get("/api/v1/users/me/activity").json()["items"]
    assert "Secret Engineering Roadmap" not in json.dumps(fin_act)
    assert all(item["document_id"] != doc_eng_id for item in fin_act)


def test_websocket_alerts_requires_admin_session(risk_env) -> None:
    client: TestClient = risk_env["client"]

    # Unauthenticated WS connection closed with 1008.
    client.cookies.clear()
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/api/v1/ws/alerts"):
            pass
    assert exc_info.value.code == 1008

    # Non-admin employee WS connection closed with 1008.
    _login(client, "ada@vaultiq.demo", "AdaPass!123")
    with pytest.raises(WebSocketDisconnect) as emp_exc:
        with client.websocket_connect("/api/v1/ws/alerts"):
            pass
    assert emp_exc.value.code == 1008

    # Authenticated admin connects cleanly.
    _login(client, "priya@vaultiq.demo", "AdminPass!456")
    with client.websocket_connect("/api/v1/ws/alerts"):
        pass
