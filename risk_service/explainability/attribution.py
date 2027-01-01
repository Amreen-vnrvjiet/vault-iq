"""Exact two-variable SHAP for calibrated Isolation Forest anomaly ranks."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import logging
from threading import Lock

import numpy as np
import pandas as pd
import shap

from models.train_models import score
from preprocessing.prepare_features import session_features


LOG = logging.getLogger("vaultiq.risk")
NAMES = {
    "daily": ("daily.working_hours_logins", "daily.after_hours_logins"),
    "session": ("session.duration_minutes", "session.login_time"),
}


def coordinates(kind, values):
    # Group sine and cosine into one clock measurement. Separate work-hour and
    # after-hour counts so masked daily examples never have more late than total logins.
    if kind == "daily":
        return np.column_stack((values[:, 0] - values[:, 1], values[:, 1]))
    minutes = np.rint(np.arctan2(values[:, 1], values[:, 2]) * 720 / np.pi) % 1440
    return np.column_stack((values[:, 0], minutes))


def explain(kind, bundle, frame, expected_score):
    background = coordinates(kind, bundle["shap_background"])
    point = coordinates(kind, frame.to_numpy())

    def predict(values):
        first, second = values.T
        if kind == "daily":
            inputs = pd.DataFrame({"login_count": first + second, "after_hours_login_count": second})
        else:
            inputs = pd.DataFrame(session_features(first, second))
        return score(bundle, inputs)

    explainer = shap.ExactExplainer(predict, shap.maskers.Independent(background), feature_names=NAMES[kind])
    result = explainer(point, max_evals=4, silent=True)
    base = float(result.base_values[0])
    values = result.values[0]
    if (not np.isfinite(values).all() or not np.isclose(base, predict(background).mean(), atol=1e-9, rtol=0)
            or not np.isclose(base + values.sum(), expected_score, atol=1e-9, rtol=0)):
        raise ValueError("SHAP baseline or additivity check failed")
    items = [{"feature": name, "direction": "increases_anomaly" if value > 0 else "decreases_anomaly",
              "contribution": float(value)} for name, value in zip(NAMES[kind], values) if abs(value) > 1e-12]
    items.sort(key=lambda item: abs(item["contribution"]), reverse=True)
    return base, items


class ExplanationCache:
    """One bounded worker. A cache miss never waits for an explanation."""

    def __init__(self, models):
        self.models = models
        self.cache = OrderedDict()
        self.lock = Lock()
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="vaultiq-shap")
        self.busy = False

    def lookup(self, kind, frame, expected_score):
        key = (kind, *frame.iloc[0], expected_score)
        with self.lock:
            if key in self.cache:
                self.cache.move_to_end(key)
                return [item.copy() for item in self.cache[key]]
            if not self.busy:
                self.busy = True
                self.worker.submit(self._compute, key, kind, frame, expected_score)
        return []

    def _compute(self, key, kind, frame, expected_score):
        try:
            _, items = explain(kind, self.models[kind], frame, expected_score)
            with self.lock:
                self.cache[key] = items
                if len(self.cache) > 64:
                    self.cache.popitem(last=False)
        except Exception:
            LOG.warning("explanation_unavailable model=%s", kind)
        finally:
            with self.lock:
                self.busy = False

    def close(self):
        self.worker.shutdown(wait=True, cancel_futures=True)
