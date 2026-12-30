"""Exercise the real HTTP service with the platform's v2 schema classes and synthetic inputs."""
import json
import os
from pathlib import Path
import sys
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent))
from backend.app.risk_client.schemas import RiskAssessmentRequestV2, RiskAssessmentResponseV2
from risk_engine.demo import SCENARIOS, request_fixture, scenario_request


def check(client, payload):
    payload["request_id"] = uuid4().hex
    request = RiskAssessmentRequestV2.model_validate(payload)
    response = client.post("/api/v1/risk/assess", json=request.model_dump(mode="json"))
    result = RiskAssessmentResponseV2.model_validate(response.raise_for_status().json())
    if result.request_id != request.request_id or result.user_id != request.user_id:
        raise ValueError("Response correlation mismatch")
    return result


def verify():
    credential = os.environ.get("VAULTIQ_RISK_SERVICE_TOKEN")
    if not credential:
        raise ValueError("Set VAULTIQ_RISK_SERVICE_TOKEN before checking the service")
    with httpx.Client(base_url="http://127.0.0.1:8001", trust_env=False, timeout=3,
                      headers={"Authorization": "Bearer " + credential}) as client:
        ready = client.get("/api/v1/risk/readiness").raise_for_status().json()
        if not ready["model_ready"] or ready["contract_version"] != "2.0":
            raise ValueError("Expected ready contract 2.0 service")
        fixtures = {}
        for path in sorted((ROOT.parent / "contracts/examples").glob("risk_assess_v2_request_*.json")):
            name = path.stem.removeprefix("risk_assess_v2_request_")
            result = check(client, request_fixture(name))
            fixtures[name] = {"risk_score": result.risk_score, "recommendation": result.recommendation}
        scenarios = {}
        for case in SCENARIOS:
            result = check(client, scenario_request(case))
            if result.recommendation != case["expected"]:
                raise ValueError(f"Unexpected decision for {case['name']}")
            scenarios[case["name"]] = result.recommendation
        return {"synthetic": True, "contract_version": "2.0", "fixtures": fixtures, "scenarios": scenarios}


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
