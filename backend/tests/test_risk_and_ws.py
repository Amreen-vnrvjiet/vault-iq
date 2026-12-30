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
from app.db.models import Department, RiskAssessment, Role, SecurityAlert, User, UserRole, UserStatus
from app.db.session import get_db
from app.documents.router import get_risk_client
from app.main import create_app
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

from app.risk_client.client import RiskServiceClient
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


@pytest.fixture()
def risk_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[dict, None, None]:
    kek_b64 = base64.b64encode(os.urandom(32)).decode("ascii")
    monkeypatch.setenv("KEK_BASE64", kek_b64)
    monkeypatch.setenv("KEK_KEY_ID", "kek-test-v1")
    monkeypatch.setenv("ENCRYPTED_STORAGE_DIR", str(tmp_path / "enc_store"))
    monkeypatch.setenv("RISK_SERVICE_ENABLED", "true")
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

    state = {"captured_payloads": [], "mode": "allow"}

    def mock_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(
                200,
                json={"status": "ok", "service": "vaultiq-risk-service", "model_ready": True, "model_version": "mock-v1"},
            )
        body = json.loads(request.content.decode("utf-8"))
        state["captured_payloads"].append(body)

        mode = state["mode"]
        if mode == "timeout":
            raise httpx.ReadTimeout("simulated timeout")
        if mode == "not_ready":
            return httpx.Response(503, json={"error": {"code": "MODEL_NOT_READY", "message": "loading", "request_id": body["request_id"]}})
        if mode == "bad_schema":
            return httpx.Response(200, json={"unexpected": "shape"})

        if mode == "step_up":
            return httpx.Response(
                200,
                json={
                    "request_id": body["request_id"],
                    "user_id": body["user_id"],
                    "model_version": "vaultiq-iforest-test",
                    "feature_schema_version": "v1",
                    "daily_anomaly_score": 0.25,
                    "session_anomaly_score": 0.61,
                    "risk_score": 58,
                    "risk_level": "medium",
                    "recommendation": "step_up",
                    "reason_codes": ["NEW_DEVICE_DETECTED"],
                    "explanation": [{"feature": "new_device", "direction": "increases_anomaly", "contribution": 0.24}],
                    "assessed_at": "2026-12-29T10:30:01+00:00",
                },
            )
        if mode == "restrict":
            return httpx.Response(
                200,
                json={
                    "request_id": body["request_id"],
                    "user_id": body["user_id"],
                    "model_version": "vaultiq-iforest-test",
                    "feature_schema_version": "v1",
                    "daily_anomaly_score": 0.44,
                    "session_anomaly_score": 0.89,
                    "risk_score": 88,
                    "risk_level": "high",
                    "recommendation": "restrict",
                    "reason_codes": ["HIGH_DOWNLOAD_ACTIVITY"],
                    "explanation": [{"feature": "recent_download_requests", "direction": "increases_anomaly", "contribution": 0.35}],
                    "assessed_at": "2026-12-29T10:30:01+00:00",
                },
            )
        return httpx.Response(
            200,
            json={
                "request_id": body["request_id"],
                "user_id": body["user_id"],
                "model_version": "vaultiq-iforest-test",
                "feature_schema_version": "v1",
                "daily_anomaly_score": 0.11,
                "session_anomaly_score": 0.15,
                "risk_score": 16,
                "risk_level": "low",
                "recommendation": "allow",
                "reason_codes": ["BASELINE_BEHAVIOUR"],
                "explanation": [],
                "assessed_at": "2026-12-29T10:30:01+00:00",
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
        base_url="http://risk.internal", timeout_seconds=1.0, transport=transport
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

    # 2. Low risk allow -> decrypts & enforces privacy invariant on outbound payload.
    ada_csrf = _login(client, "ada@vaultiq.demo", "AdaPass!123")
    ok = client.post(f"/api/v1/documents/{doc_id}/access", json={"operation": "read"}, headers={"X-CSRF-Token": ada_csrf})
    assert ok.status_code == 200
    assert ok.content == secret_bytes
    assert ok.headers.get("X-Risk-Decision") == "allow"

    outbound = json.dumps(state["captured_payloads"][-1])
    assert "TopSecretPlaintextNeverSentToMLService" not in outbound
    assert "ada@vaultiq.demo" not in outbound
    assert "AdaPass!123" not in outbound
    assert "kek" not in outbound.lower()
    assert "wrapped_dek" not in outbound

    # 3. Medium risk step_up -> 202 JSON, NO plaintext, creates SecurityAlert.
    state["mode"] = "step_up"
    step_up = client.post(f"/api/v1/documents/{doc_id}/access", json={"operation": "read"}, headers={"X-CSRF-Token": ada_csrf})
    assert step_up.status_code == 202
    assert step_up.json()["decision"] == "step_up"
    assert secret_bytes not in step_up.content

    # 4. High risk restrict -> 403 POLICY_DENIED, NO plaintext, creates SecurityAlert.
    state["mode"] = "restrict"
    restricted = client.post(f"/api/v1/documents/{doc_id}/access", json={"operation": "read"}, headers={"X-CSRF-Token": ada_csrf})
    assert restricted.status_code == 403
    assert secret_bytes not in restricted.content

    with session_factory() as db:
        assert len(db.scalars(select(RiskAssessment)).all()) == 3
        assert len(db.scalars(select(SecurityAlert)).all()) == 2

    # 5. Timeout / 503 / malformed schema -> fail safe 503 RISK_SERVICE_UNAVAILABLE.
    for failure_mode in ("timeout", "not_ready", "bad_schema"):
        state["mode"] = failure_mode
        fail_res = client.post(f"/api/v1/documents/{doc_id}/access", json={"operation": "read"}, headers={"X-CSRF-Token": ada_csrf})
        assert fail_res.status_code == 503
        assert fail_res.json()["error"]["code"] == "RISK_SERVICE_UNAVAILABLE"

    # 6. Admin system-health reports Risk API readiness cleanly.
    _login(client, "priya@vaultiq.demo", "AdminPass!456")
    health_res = client.get("/api/v1/admin/system-health")
    assert health_res.status_code == 200
    assert health_res.json()["risk_service"]["model_ready"] is True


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
