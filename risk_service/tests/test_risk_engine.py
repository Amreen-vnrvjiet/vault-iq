from pathlib import Path
import sys

import joblib
from jsonschema import ValidationError
import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from preprocessing.prepare_features import daily_counts, session_features
from risk_engine.demo import SCENARIOS, request_fixture, scenario_request
from risk_engine.engine import ModelUnavailable, RiskEngine
from risk_engine.history import daily_features, instant, session_vector
from risk_engine.rules import POLICY, contextual_points, decide


ARTIFACTS = ROOT / "data" / "engine-v1"


@pytest.fixture(scope="module")
def engine():
    return RiskEngine(ARTIFACTS)


@pytest.mark.parametrize("name,expected", [
    ("logout", "BOTH_MODELS"), ("expired", "DAILY_ONLY"), ("missing_history", "NO_HISTORY"),
    ("empty_day", "NO_HISTORY"), ("zero_login_day", "DAILY_ONLY"),
    ("weekend", "BOTH_MODELS"), ("weekday_cutoffs", "BOTH_MODELS"),
])
def test_shared_requests(engine, name, expected):
    request = request_fixture(name)
    result = engine.assess(request)
    assert expected in result["reason_codes"]
    assert result["request_id"] == request["request_id"]
    assert result["explanation"] == []
    assert 0 <= result["risk_score"] <= 100
    assert (result["daily_anomaly_score"] is not None) == (expected != "NO_HISTORY")
    assert (result["session_anomaly_score"] is not None) == (expected == "BOTH_MODELS")
    if expected == "NO_HISTORY":
        assert result["recommendation"] == "step_up"


@pytest.mark.parametrize("name,total,outside,weekend", [
    ("weekday_cutoffs", 4, 2, 0), ("weekend", 1, 1, 1), ("zero_login_day", 0, 0, 0),
])
def test_daily_matches_offline(name, total, outside, weekend):
    request = request_fixture(name)
    actual = daily_features(request["history"]["daily"], instant(request["event_time"]))
    source = pd.DataFrame({"n_logon": [total], "n_afterhourlogon": [0 if weekend else outside],
                           "isweekend": [weekend]})
    pd.testing.assert_frame_equal(actual, daily_counts(source), check_dtype=False)


def test_overnight_session_and_session_only(engine):
    request = request_fixture("logout")
    request["history"]["daily"] = None
    window = request["history"]["session"]
    window["events"] = [window["events"][0], window["events"][-1]]
    window["window_start"] = window["events"][0]["event_time"] = "2026-12-28T18:29:30Z"
    window["window_end"] = window["events"][-1]["event_time"] = "2026-12-28T18:31:00Z"
    actual = session_vector(window, instant(request["event_time"]), request["session_id"])
    np.testing.assert_allclose(actual.iloc[0], list(session_features(1.5, 1439).values()))
    request = request_fixture("logout")
    request["history"]["daily"] = None
    result = engine.assess(request)
    assert "SESSION_ONLY" in result["reason_codes"]
    assert result["daily_anomaly_score"] is None
    assert result["session_anomaly_score"] is not None


@pytest.mark.parametrize("case", SCENARIOS, ids=lambda case: case["name"])
def test_synthetic_scenarios(engine, case):
    request = scenario_request(case)
    result = engine.assess(request)
    assert result["recommendation"] == case["expected"]
    if case["name"] == "honeyfile":
        assert result["risk_score"] < 40 and "HONEYFILE_ACCESS" in result["reason_codes"]
    if case["name"] == "bulk_with_both_models":
        assert "BOTH_MODELS" in result["reason_codes"]
        assert result["risk_score"] == pytest.approx(60 * max(
            result["daily_anomaly_score"], result["session_anomaly_score"]) + 36)


@pytest.mark.parametrize("field", list(POLICY["count_rules"]))
def test_count_thresholds(field):
    context = request_fixture("expired")["context"]
    limit, points, code = POLICY["count_rules"][field]
    context[field] = limit - 1
    assert contextual_points(context, "internal") == (0, [])
    context[field] = limit
    assert contextual_points(context, "internal") == (points, [code])


@pytest.mark.parametrize("daily,session,action", [
    (0.499999, 0.1, "allow"), (0.5, 0.1, "step_up"), (0.1, 0.999999, "step_up"),
    (0.1, 1, "restrict"), (1, None, "restrict"),
])
def test_unrounded_boundaries_and_maximum(daily, session, action):
    context = request_fixture("expired")["context"]
    context["denied_requests_10m"] = 3
    risk, _, recommendation = decide({"daily": daily, "session": session}, context, "internal", [])
    assert risk == pytest.approx(60 * max(daily, session or 0) + 10)
    assert recommendation == action


def test_model_alone_cannot_deny_and_unknowns_are_explicit():
    context = request_fixture("expired")["context"]
    risk, _, action = decide({"daily": 1.0, "session": None}, context, "internal", [])
    assert (risk, action) == (60, "step_up")
    context["new_device"] = None
    assert contextual_points(context, "internal") == (10, ["CONTEXT_INCOMPLETE"])
    with pytest.raises(ValueError):
        decide({"daily": 1.1, "session": None}, context, "internal", [])


@pytest.mark.parametrize("case", ["future", "partial", "duplicate", "wrong_day", "current_session",
                                  "wrong_end", "mixed_id", "bad_order", "too_long"])
def test_invalid_history(engine, case):
    request = request_fixture("logout")
    day, session = request["history"].values()
    events = session["events"]
    if case == "future":
        session["window_end"] = events[-1]["event_time"] = "2026-12-30T01:00:00Z"
    elif case == "partial":
        events.pop()
    elif case == "duplicate":
        day["events"].append(day["events"][0])
    elif case == "wrong_day":
        day["window_start"] = "2026-12-27T18:30:01Z"
    elif case == "current_session":
        request["session_id"] = events[0]["session_id"]
    elif case == "wrong_end":
        events[-1]["event_time"] = "2026-12-28T09:44:00Z"
    elif case == "mixed_id":
        events[-1]["session_id"] = "different"
    elif case == "bad_order":
        events[1]["event_time"] = "2026-12-28T01:59:00Z"
    else:
        session["window_end"] = events[-1]["event_time"] = "2026-12-28T10:01:00Z"
    with pytest.raises(ValueError):
        engine.assess(request)


@pytest.mark.parametrize("case", ["bad_utc", "no_context", "negative_count", "version", "oversized"])
def test_malformed_request(engine, case):
    request = request_fixture("logout")
    if case == "bad_utc":
        request["event_time"] = "2026-12-29T10:30:00+05:30"
    elif case == "no_context":
        del request["context"]["after_hours"]
    elif case == "negative_count":
        request["context"]["denied_requests_10m"] = -1
    elif case == "version":
        request["contract_version"] = "1.0"
    else:
        request["history"]["daily"]["events"] *= 1667
    with pytest.raises(ValidationError):
        engine.assess(request)


def test_unseen_features_are_not_scored(engine):
    request = request_fixture("expired")
    events = request["history"]["daily"]["events"]
    events[:] = [dict(events[0], event_id=str(i), session_id=str(i)) for i in range(9)]
    result = engine.assess(request)
    assert result["daily_anomaly_score"] is None
    assert result["recommendation"] == "step_up"
    assert "DAILY_UNSUPPORTED" in result["reason_codes"]


def test_session_below_training_duration_is_not_scored(engine):
    request = request_fixture("logout")
    window = request["history"]["session"]
    window["events"] = [window["events"][0], window["events"][-1]]
    window["window_end"] = window["events"][-1]["event_time"] = "2026-12-28T02:00:30Z"
    result = engine.assess(request)
    assert result["session_anomaly_score"] is None
    assert result["daily_anomaly_score"] is not None
    assert "SESSION_UNSUPPORTED" in result["reason_codes"]


def test_score_changes_only_with_history(engine):
    request = request_fixture("logout")
    original = engine.assess(request)
    request["context"].update(new_device=True, denied_requests_10m=3)
    modified = engine.assess(request)
    for key in ("daily_anomaly_score", "session_anomaly_score"):
        assert original[key] == modified[key]
    assert modified["risk_score"] > original["risk_score"]


def test_missing_or_incompatible_artifacts_stop_assessment(tmp_path):
    with pytest.raises(ModelUnavailable):
        RiskEngine(tmp_path)
    path = "daily_isolation_forest.joblib"
    model = joblib.load(ARTIFACTS / path)
    model["features"].reverse()
    joblib.dump(model, tmp_path / path)
    with pytest.raises(ModelUnavailable):
        RiskEngine(tmp_path)
