"""Run a local HTTP smoke test and a synthetic review-rate check on port 8001."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import secrets
import sys
from threading import Thread
from time import monotonic, perf_counter, sleep

import httpx
import numpy as np
import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from risk_api.main import app
from risk_engine.demo import SCENARIOS, request_fixture, scenario_request


ASSESS = "/api/v1/risk/assess"


def assess(client, payload):
    result = client.post(ASSESS, json=payload).raise_for_status().json()
    app.state.engine.response_validator.validate(result)
    if result["request_id"] != payload["request_id"]:
        raise ValueError("Request correlation failed")
    return result


def ordinary_requests(client):
    # A controlled grid, not a sample of real employee activity.
    results = []
    for hour in (8, 9, 10, 11, 12, 13):
        for duration in (15, 30, 60, 120, 180, 240):
            payload = request_fixture("logout")
            payload["request_id"] = f"synthetic-{hour}-{duration}"
            payload["document"]["sensitivity"] = "internal"
            payload["context"]["sensitive_requests_10m"] = 0
            start = datetime.fromisoformat(f"2026-12-28T{hour:02d}:00:00+05:30")
            end = start + timedelta(minutes=duration)
            for window in payload["history"].values():
                window["events"] = [window["events"][0], window["events"][-1]]
                window["events"][0]["event_time"] = start.astimezone(timezone.utc).isoformat()
                window["events"][-1]["event_time"] = end.astimezone(timezone.utc).isoformat()
            session = payload["history"]["session"]
            session["window_start"] = session["events"][0]["event_time"]
            session["window_end"] = session["events"][-1]["event_time"]
            response = assess(client, payload)
            results.append({"login_hour_ist": hour, "duration_minutes": duration,
                            "risk_score": response["risk_score"], "recommendation": response["recommendation"],
                            "session_score": response["session_anomaly_score"]})
    return results


def benchmark(client):
    report = {"synthetic": True, "service": client.get("/health").raise_for_status().json(),
              "readiness": client.get("/api/v1/risk/readiness").raise_for_status().json()}
    wrong_token = secrets.token_urlsafe(32)
    assert client.post(ASSESS, json=request_fixture("logout"),
                       headers={"Authorization": f"Bearer {wrong_token}"}).status_code == 401
    payload = request_fixture("logout")
    start = perf_counter()
    first = assess(client, payload)
    report["first_request_ms"] = (perf_counter() - start) * 1000
    deadline = monotonic() + 50
    while monotonic() < deadline:
        replay = assess(client, payload)
        if replay["explanation"]:
            break
        sleep(0.1)
    else:
        raise TimeoutError("No verified SHAP output on replay")
    assert first["risk_score"] == replay["risk_score"]
    report["first_explanation_seconds"] = perf_counter() - start
    report["example"] = replay
    times = []
    for _ in range(50):
        start = perf_counter()
        response = assess(client, payload)
        times.append((perf_counter() - start) * 1000)
        assert response["explanation"] == replay["explanation"]
    report["loopback_ms"] = {"samples": len(times), "median": float(np.median(times)),
                             "p95": float(np.percentile(times, 95))}
    report["scenarios"] = {}
    for case in SCENARIOS:
        result = assess(client, scenario_request(case))
        assert result["recommendation"] == case["expected"]
        report["scenarios"][case["name"]] = result["recommendation"]
    report["ordinary_grid"] = ordinary_requests(client)
    return report


if __name__ == "__main__":
    credential = secrets.token_urlsafe(32)
    os.environ["VAULTIQ_RISK_SERVICE_TOKEN"] = credential
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8001,
                                         log_level="warning", access_log=False))
    thread = Thread(target=server.run)
    thread.start()
    try:
        deadline = monotonic() + 15
        while not server.started and thread.is_alive() and monotonic() < deadline:
            sleep(0.05)
        if not server.started:
            raise RuntimeError("Local service did not start")
        with httpx.Client(base_url="http://127.0.0.1:8001", trust_env=False, timeout=3,
                          headers={"Authorization": "Bearer " + credential}) as client:
            print(json.dumps(benchmark(client), indent=2))
    finally:
        server.should_exit = True
        thread.join(timeout=50)
