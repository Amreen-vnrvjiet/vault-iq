"""Phase 3 risk assessment for trusted, server-generated v2 payloads."""
from datetime import datetime, timezone
import json
from pathlib import Path

import joblib
from jsonschema import Draft202012Validator, ValidationError
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.utils.validation import check_is_fitted

from models.train_models import SERVICE, SESSION_LIMIT, score
from preprocessing.prepare_features import FEATURES
from risk_engine.history import daily_features, instant, session_vector
from risk_engine.rules import decide


class ModelUnavailable(RuntimeError):
    """An invalid or missing model must stop assessment, even without history."""


def validator(kind):
    path = SERVICE.parent / "contracts" / "schemas" / f"risk_assess_{kind}_v2.schema.json"
    schema = json.loads(path.read_text(encoding="utf8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)


def load_bundle(directory, kind, manifest):
    # Joblib is executable serialization. Only load locally built, trusted artifacts.
    bundle = joblib.load(directory / f"{kind}_isolation_forest.joblib")
    estimator = bundle["estimator"]
    names = [field["name"] for field in manifest[kind]["features_in_order"]]
    if (bundle["contract_version"] != "2.0" or bundle["feature_schema_version"] != "v1"
            or bundle["granularity"] != kind or bundle["model_version"] != f"{kind}-iforest-v1"
            or bundle["feature_spec"] != manifest[kind] or bundle["features"] != names
            or names != FEATURES[kind] or not isinstance(estimator, IsolationForest)
            or list(estimator.feature_names_in_) != names):
        raise ValueError("Incompatible model or feature schema")
    check_is_fitted(estimator)
    ref = bundle["reference"]
    if (not isinstance(ref, np.ndarray) or ref.ndim != 1 or len(ref) != bundle["train_rows"]
            or not len(ref) or not np.isfinite(ref).all() or np.any(np.diff(ref) < 0)
            or not 0 <= bundle["threshold"] <= 1
            or bundle["calibration"] != "training midrank percentile of negative score_samples"):
        raise ValueError("Invalid calibration")
    support = bundle["support"]
    background = bundle.get("shap_background")
    if background is not None and (not isinstance(background, np.ndarray)
                                   or background.shape != (16, len(names))
                                   or not np.isfinite(background).all()):
        raise ValueError("Invalid SHAP background")
    if kind == "daily":
        pairs = {tuple(pair) for pair in support["pairs"]}
        if not pairs or any(not 0 <= outside <= total for total, outside in pairs):
            raise ValueError("Invalid login support")
        support["pairs"] = pairs
    else:
        minutes = set(support["start_minutes"])
        low, high = support["duration_range"]
        if (not minutes or not all(0 <= minute < 1440 for minute in minutes)
                or not 0 < low <= high <= SESSION_LIMIT or bundle["session_limit_minutes"] != SESSION_LIMIT):
            raise ValueError("Invalid session support")
        support["start_minutes"] = minutes
    return bundle


def supported(kind, frame, support):
    if kind == "daily":
        return tuple(frame.iloc[0]) in support["pairs"]
    row = frame.iloc[0]
    minute = round(np.arctan2(row.start_sin, row.start_cos) * 720 / np.pi) % 1440
    low, high = support["duration_range"]
    return minute in support["start_minutes"] and low <= row.duration_minutes <= high


class RiskEngine:
    def __init__(self, directory):
        self.request_validator = validator("request")
        self.response_validator = validator("response")
        try:
            manifest = json.loads((SERVICE / "feature_schema_v1.json").read_text(encoding="utf8"))
            self.models = {kind: load_bundle(Path(directory), kind, manifest) for kind in FEATURES}
        except Exception as exc:
            raise ModelUnavailable("Both compatible models and calibration are required") from exc

    def assess(self, request, *, explanations=None):
        self.request_validator.validate(request)
        context = request["context"]
        document = request["document"]
        operation = document["operation"]
        if context["attempted_action"] != operation or request["event_type"] != f"document_{operation}_request":
            raise ValueError("Inconsistent requested operation")
        requested = instant(request["event_time"])
        history = request["history"]
        vectors = {
            "daily": daily_features(history["daily"], requested),
            "session": session_vector(history["session"], requested, request["session_id"]),
        }
        scores = {"daily": None, "session": None}
        reasons = []
        for kind, frame in vectors.items():
            if frame is None:
                continue
            model = self.models[kind]
            if not supported(kind, frame, model["support"]):
                if "OUTSIDE_TRAINING_SUPPORT" not in reasons:
                    reasons.append("OUTSIDE_TRAINING_SUPPORT")
                reasons.append(f"{kind.upper()}_UNSUPPORTED")
                continue
            try:
                value = float(score(model, frame)[0])
            except (ValueError, IndexError, RuntimeError) as exc:
                raise ModelUnavailable("Model scoring failed") from exc
            scores[kind] = value
            if value >= model["threshold"]:
                reasons.append(f"{kind.upper()}_ANOMALY")
        risk, level, action = decide(scores, context, document["sensitivity"], reasons)
        contributions = []
        if explanations is not None and action != "allow" and "HONEYFILE_ACCESS" not in reasons:
            # Explain the model that supplied A. Contextual rules retain their own reason codes.
            available = [kind for kind, value in scores.items() if value is not None]
            if available:
                kind = max(available, key=scores.get)
                contributions = explanations.lookup(kind, vectors[kind], scores[kind])
        result = {
            "contract_version": "2.0", "request_id": request["request_id"], "user_id": request["user_id"],
            "model_version": "vaultiq-iforest-v1", "feature_schema_version": "v1",
            "daily_anomaly_score": scores["daily"], "session_anomaly_score": scores["session"],
            "risk_score": risk, "risk_level": level, "recommendation": action,
            "reason_codes": reasons, "explanation": contributions,
            "assessed_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            self.response_validator.validate(result)
        except ValidationError as exc:
            raise ModelUnavailable("Invalid risk response") from exc
        return result
