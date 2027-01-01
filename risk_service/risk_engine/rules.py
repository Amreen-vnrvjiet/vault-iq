"""Versioned prototype policy. The platform still owns authorization and enforcement."""
from decimal import Decimal
import json
from pathlib import Path


POLICY = json.loads(Path(__file__).with_name("policy.json").read_text(encoding="utf8"))


def contextual_points(context, sensitivity):
    points = POLICY["sensitivity_points"][sensitivity]
    reasons = ["SENSITIVE_DOCUMENT"] if points else []
    for field, (limit, weight, code) in POLICY["count_rules"].items():
        if context[field] is not None and context[field] >= limit:
            points += weight
            reasons.append(code)
    for field, (weight, code) in POLICY["flag_rules"].items():
        if context[field] is True:
            points += weight
            reasons.append(code)
    if any(value is None for value in context.values()):
        points += POLICY["unknown_points"]
        reasons.append("CONTEXT_INCOMPLETE")
    return min(points, 100), reasons


def decide(scores, context, sensitivity, reasons):
    points, rules = contextual_points(context, sensitivity)
    reasons.extend(rules)
    present = [s for s in scores.values() if s is not None]
    if any(not 0 <= s <= 1 for s in present):
        raise ValueError("Anomaly score outside [0, 1]")
    if present:
        risk = (Decimal(str(POLICY["anomaly_weight"])) * Decimal(str(max(present))) * 100
                + Decimal(str(POLICY["context_weight"])) * points)
        status = "BOTH_MODELS" if len(present) == 2 else (
            "DAILY_ONLY" if scores["daily"] is not None else "SESSION_ONLY")
    else:
        risk = Decimal(points)
        status = "NO_HISTORY"
    reasons.append(status)
    sensitive_cold_start = not present and sensitivity in {"confidential", "restricted"}
    if sensitive_cold_start:
        reasons.append("SENSITIVE_NO_HISTORY")
    if context["honeyfile_access"] is True:
        reasons.append("HONEYFILE_ACCESS")
    if context["honeyfile_access"] is True or risk >= POLICY["deny_at"]:
        level, action = "high", "restrict"
    elif risk >= POLICY["review_at"]:
        level, action = "medium", "step_up"
    else:
        level = "low"
        hold = sensitive_cold_start or context["honeyfile_access"] is None or "OUTSIDE_TRAINING_SUPPORT" in reasons
        action = "step_up" if hold else "allow"
    return float(risk), level, action
