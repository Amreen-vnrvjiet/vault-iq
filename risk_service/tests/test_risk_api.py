from pathlib import Path
import secrets
import sys
from threading import Event
from time import monotonic, sleep

from fastapi.testclient import TestClient
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from explainability import attribution
from risk_api.main import app
from risk_engine.demo import SCENARIOS, request_fixture, scenario_request
from risk_engine.history import daily_features, instant, session_vector


ASSESS = "/api/v1/risk/assess"
READY = "/api/v1/risk/readiness"
TEST_TOKEN = secrets.token_urlsafe(32)
AUTH = {"Authorization": f"Bearer {TEST_TOKEN}"}


@pytest.fixture(scope="module")
def client():
    with pytest.MonkeyPatch.context() as env:
        env.setenv("VAULTIQ_RISK_SERVICE_TOKEN", TEST_TOKEN)
        env.setenv("VAULTIQ_RISK_MODEL_DIR", str(ROOT / "data/api-v1"))
        with TestClient(app) as api:
            yield api


def test_health_readiness_and_authentication(client):
    assert client.get("/health").json()["status"] == "ok"
    ready = client.get(READY).json()
    assert ready["model_ready"] and set(ready["model_versions"]) == {"daily", "session"}
    wrong_token = secrets.token_urlsafe(32)
    for headers in ({}, {"Authorization": f"Bearer {wrong_token}"}):
        response = client.post(ASSESS, json=request_fixture("logout"), headers=headers)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "SERVICE_UNAUTHORIZED"
        assert wrong_token not in response.text


@pytest.mark.parametrize("name", ["logout", "expired", "missing_history", "empty_day",
                                   "zero_login_day", "weekday_cutoffs", "weekend"])
def test_contract_cases(client, name):
    payload = request_fixture(name)
    response = client.post(ASSESS, json=payload, headers=AUTH)
    assert response.status_code == 200
    result = response.json()
    app.state.engine.response_validator.validate(result)
    expected = app.state.engine.assess(payload)
    for field in expected.keys() - {"assessed_at", "explanation"}:
        assert result[field] == expected[field]
    if name in {"missing_history", "empty_day"}:
        assert result["explanation"] == []


@pytest.mark.parametrize("case", SCENARIOS, ids=lambda case: case["name"])
def test_synthetic_decisions(client, case):
    response = client.post(ASSESS, json=scenario_request(case), headers=AUTH)
    assert response.status_code == 200
    result = response.json()
    assert result["recommendation"] == case["expected"]
    if case["name"] == "honeyfile" or case.get("missing_history"):
        assert not result["explanation"]


@pytest.mark.parametrize("case", ["version", "future", "extra", "bad_count", "wrong_operation", "partial"])
def test_invalid_input_is_redacted(client, case):
    payload = request_fixture("logout")
    if case == "version":
        payload["contract_version"] = "1.0"
    elif case == "future":
        payload["history"]["session"]["window_end"] = "2027-01-01T00:00:00Z"
    elif case == "extra":
        payload["document"]["content"] = "private-fixture-data"
    elif case == "bad_count":
        payload["context"]["login_attempts_24h"] = True
    elif case == "wrong_operation":
        payload["context"]["attempted_action"] = "read"
    else:
        payload["history"]["session"]["events"].pop()
    response = client.post(ASSESS, json=payload, headers=AUTH)
    assert response.status_code == 422
    assert response.json()["error"]["request_id"] == payload["request_id"]
    assert "private-fixture-data" not in response.text


@pytest.mark.parametrize("kind,name", [("daily", "zero_login_day"), ("session", "logout")])
def test_shap_additivity_and_rank(client, kind, name):
    payload = request_fixture(name)
    result = app.state.engine.assess(payload)
    requested = instant(payload["event_time"])
    window = payload["history"][kind]
    frame = (daily_features(window, requested) if kind == "daily" else
             session_vector(window, requested, payload["session_id"]))
    expected = result[kind + "_anomaly_score"]
    base, items = attribution.explain(kind, app.state.engine.models[kind], frame, expected)
    assert base + sum(item["contribution"] for item in items) == pytest.approx(expected, abs=1e-9)
    assert all(item["feature"].startswith(kind + ".") for item in items)
    assert all((item["contribution"] > 0) == (item["direction"] == "increases_anomaly") for item in items)
    magnitudes = [abs(item["contribution"]) for item in items]
    assert magnitudes == sorted(magnitudes, reverse=True)
    with pytest.raises(ValueError):
        attribution.explain(kind, app.state.engine.models[kind], frame, expected + 0.01)


def test_explanation_does_not_block_decision(client, monkeypatch):
    entered = Event()
    release = Event()
    original = attribution.explain

    def delayed(*args):
        entered.set()
        if not release.wait(10):
            raise RuntimeError("Explanation timed out")
        return original(*args)

    monkeypatch.setattr(attribution, "explain", delayed)
    payload = request_fixture("logout")
    session = payload["history"]["session"]
    session["window_end"] = session["events"][-1]["event_time"] = "2026-12-28T09:46:00Z"
    # The worker can already be occupied by a prior fixture. Drain it before this test.
    app.state.explanations.worker.submit(lambda: None).result(timeout=45)
    try:
        result = client.post(ASSESS, json=payload, headers=AUTH).json()
        assert entered.wait(2)
        assert result["recommendation"] == "step_up" and result["explanation"] == []
        other = client.post(ASSESS, json=request_fixture("weekend"), headers=AUTH)
        assert other.status_code == 200
    finally:
        release.set()
    deadline = monotonic() + 10
    while monotonic() < deadline:
        replay = client.post(ASSESS, json=payload, headers=AUTH).json()
        if replay["explanation"]:
            break
        sleep(0.05)
    assert replay["explanation"]
    assert replay["risk_score"] == result["risk_score"]
    assert replay["recommendation"] == result["recommendation"]


def test_scoring_failure_returns_no_score(client, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("private error")

    monkeypatch.setattr(app.state.engine, "assess", fail)
    response = client.post(ASSESS, json=request_fixture("logout"), headers=AUTH)
    assert response.status_code == 503
    assert "risk_score" not in response.text and "private error" not in response.text


def test_invalid_model_output_fails_closed(client, monkeypatch):
    estimator = app.state.engine.models["daily"]["estimator"]
    monkeypatch.setattr(estimator, "score_samples", lambda frame: [float("nan")])
    response = client.post(ASSESS, json=request_fixture("expired"), headers=AUTH)
    assert response.status_code == 503
    assert "risk_score" not in response.text


def test_rules_only_and_allowed_requests_skip_shap(client, monkeypatch):
    def unexpected(*args):
        pytest.fail("Unexpected SHAP request")

    monkeypatch.setattr(app.state.explanations, "lookup", unexpected)
    for name in ("expired", "missing_history"):
        response = client.post(ASSESS, json=request_fixture(name), headers=AUTH)
        assert response.status_code == 200
        assert response.json()["explanation"] == []


@pytest.mark.parametrize("missing", ["models", "credential"])
def test_unready_service_fails_closed(tmp_path, monkeypatch, missing):
    monkeypatch.setenv("VAULTIQ_RISK_MODEL_DIR", str(tmp_path if missing == "models" else ROOT / "data/api-v1"))
    if missing == "credential":
        monkeypatch.delenv("VAULTIQ_RISK_SERVICE_TOKEN", raising=False)
    else:
        monkeypatch.setenv("VAULTIQ_RISK_SERVICE_TOKEN", TEST_TOKEN)
    with TestClient(app) as api:
        assert api.get("/health").status_code == 200
        assert api.get(READY).status_code == 503
        response = api.post(ASSESS, json=request_fixture("missing_history"), headers=AUTH)
        assert response.status_code == 503
        assert "risk_score" not in response.text
