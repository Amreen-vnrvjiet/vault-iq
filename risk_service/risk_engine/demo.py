"""Replay synthetic requests using the locally packaged models. No live API calls."""
import json
from pathlib import Path

from risk_engine.engine import RiskEngine
from risk_engine.rules import POLICY


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT.parent / "contracts" / "examples"
SCENARIOS = json.loads((ROOT / "tests/fixtures/phase3_scenarios.json").read_text())["scenarios"]


def request_fixture(name):
    return json.loads((EXAMPLES / f"risk_assess_v2_request_{name}.json").read_text())


def scenario_request(case):
    request = request_fixture(case.get("base", "expired"))
    request["request_id"] = "synthetic-" + case["name"]
    request["context"].update(case["context"])
    if case.get("missing_history"):
        request["history"] = {"daily": None, "session": None}
    if "sensitivity" in case:
        request["document"]["sensitivity"] = case["sensitivity"]
    return request


if __name__ == "__main__":
    engine = RiskEngine(ROOT / "data/engine-v1")
    report = {"synthetic": True, "policy": POLICY["version"], "results": {}}
    for case in SCENARIOS:
        result = engine.assess(scenario_request(case))
        if result["recommendation"] != case["expected"]:
            raise RuntimeError(f"Unexpected recommendation for {case['name']}")
        report["results"][case["name"]] = result
    print(json.dumps(report, indent=2))
