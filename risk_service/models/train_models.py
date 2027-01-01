"""Train CPU-only CERT candidates and select operating points on validation."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import average_precision_score, confusion_matrix, roc_auc_score, roc_curve
from sklearn.neighbors import LocalOutlierFactor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits


SERVICE = Path(__file__).resolve().parents[1]
SEED = 42
TRAIN_ROWS = 30_000
FPR_LIMIT = 0.01
SESSION_LIMIT = 480


def load_data(directory, kind, manifest):
    x = pd.read_parquet(directory / f"{kind}_features.parquet")
    metadata = pd.read_parquet(directory / f"{kind}_evaluation.parquet")
    fields = manifest[kind]["features_in_order"]
    if list(x) != [field["name"] for field in fields] or list(x.dtypes.astype(str)) != [
        field["dtype"] for field in fields
    ]:
        raise ValueError(f"{kind}: feature schema mismatch")
    if len(x) != len(metadata) or not metadata.positive.eq(metadata.scenario.ne(0)).all():
        raise ValueError("Unaligned features or labels")
    if not np.isfinite(x.to_numpy()).all():
        raise ValueError("Incomplete features")
    for split in ("train", "validation", "test"):
        low, high = manifest["partitions"][split + "_inclusive"]
        if not metadata.day.between(low, high).eq(metadata.partition.eq(split)).all():
            raise ValueError(f"Invalid {split} dates")
    return x, metadata


def fit(train, algorithm="iforest", *, trees=100, seed=SEED, max_samples=256):
    if algorithm == "iforest":
        model = IsolationForest(n_estimators=trees, max_samples=min(max_samples, len(train)),
                                contamination="auto", random_state=seed, n_jobs=2)
    else:
        model = make_pipeline(StandardScaler(), LocalOutlierFactor(
            n_neighbors=20, novelty=True, n_jobs=1))
    start = perf_counter()
    model.fit(train)
    fit_seconds = perf_counter() - start
    # More negative sklearn scores indicate greater anomaly. Preserve ties.
    reference = np.sort(-model.score_samples(train))
    if not np.isfinite(reference).all():
        raise ValueError("Nonfinite calibration scores")
    return {"estimator": model, "features": list(train), "reference": reference,
            "algorithm": algorithm, "fit_seconds": fit_seconds, "train_rows": len(train)}


def score(bundle, frame):
    if list(frame) != bundle["features"] or not np.isfinite(frame.to_numpy()).all():
        raise ValueError("Invalid scoring inputs")
    if "login_count" in frame:
        counts = frame[["login_count", "after_hours_login_count"]].to_numpy()
        if (counts < 0).any() or (counts != np.floor(counts)).any() or (counts[:, 1] > counts[:, 0]).any():
            raise ValueError("Invalid daily login counts")
    if "duration_minutes" in frame and (frame.duration_minutes <= 0).any():
        raise ValueError("Expected a completed session with positive duration")
    if "start_sin" in frame and not np.allclose(frame.start_sin**2 + frame.start_cos**2, 1):
        raise ValueError("Invalid session start time")
    raw = -bundle["estimator"].score_samples(frame)
    if not np.isfinite(raw).all():
        raise ValueError("Nonfinite model output")
    ref = bundle["reference"]
    return (ref.searchsorted(raw, side="left") + ref.searchsorted(raw, side="right")) / (2 * len(ref))


def select_threshold(y, values, fpr_limit=FPR_LIMIT):
    # ROC points group tied scores. Choose maximum recall within the false-positive budget.
    fpr, recall, thresholds = roc_curve(y, values, drop_intermediate=False)
    eligible = np.flatnonzero(fpr <= fpr_limit)
    best = eligible[np.argmax(recall[eligible])]
    if not np.isfinite(thresholds[best]):
        raise ValueError("No usable threshold within the validation false-positive budget")
    return float(thresholds[best])


def metrics(y, values, threshold):
    predicted = values >= threshold
    tn, fp, fn, tp = confusion_matrix(y, predicted, labels=[False, True]).ravel()
    return {
        "rows": len(y), "positives": int(y.sum()), "threshold": threshold,
        "tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp),
        "precision": float(tp / (tp + fp)) if tp + fp else 0.0,
        "recall": float(tp / (tp + fn)), "f1": float(2 * tp / (2 * tp + fp + fn)),
        "fpr": float(fp / (fp + tn)), "alert_rate": float(predicted.mean()),
        "roc_auc": float(roc_auc_score(y, values)), "ap": float(average_precision_score(y, values)),
    }


def evaluate(bundle, frame, labels, threshold=None):
    start = perf_counter()
    values = score(bundle, frame[bundle["features"]])
    seconds = perf_counter() - start
    if threshold is None:
        threshold = select_threshold(labels.positive, values)
    result = metrics(labels.positive, values, threshold)
    result["scoring_seconds"] = seconds
    result["batch_us_per_row"] = seconds * 1e6 / len(frame)
    result["scenario_detections"] = {
        str(s): int(((values >= threshold) & labels.scenario.eq(s)).sum()) for s in range(1, 5)
    }
    return result, values


def validation(directory, output, kind, manifest):
    x, labels = load_data(directory, kind, manifest)
    normal = x[labels.partition.eq("train") & ~labels.positive]
    sample = normal.sample(n=TRAIN_ROWS, random_state=SEED)
    valid = labels.partition.eq("validation")
    if kind == "session":
        valid &= x.duration_minutes.le(SESSION_LIMIT)
    frame, truth = x[valid], labels[valid]
    candidates = {"full": sample}
    if kind == "session":
        candidates["clock_only"] = sample[["start_sin", "start_cos"]]
        candidates["duration_only"] = sample[["duration_minutes"]]
        candidates["within_ttl"] = normal[normal.duration_minutes.le(SESSION_LIMIT)].sample(
            n=TRAIN_ROWS, random_state=SEED)
    results = {}
    for name, train in candidates.items():
        bundle = fit(train)
        result, _ = evaluate(bundle, frame, truth)
        result.update(fit_seconds=bundle["fit_seconds"], train_rows=len(train))
        results[name] = result
        print(kind, name, json.dumps(result), flush=True)
        joblib.dump(bundle, output / f"{kind}_{name}.joblib", compress=3)
    if kind == "daily":
        counts = Counter(map(tuple, sample.to_numpy()))
        rarity = np.array([1 - counts[tuple(row)] / len(sample) for row in frame.to_numpy()])
        results["frequency"] = metrics(truth.positive, rarity, select_threshold(truth.positive, rarity))
        print(kind, "frequency", json.dumps(results["frequency"]), flush=True)
    else:
        full = joblib.load(output / "session_full.joblib")
        all_validation = labels.partition.eq("validation")
        result, _ = evaluate(full, x[all_validation], labels[all_validation],
                             results["full"]["threshold"])
        results["full_all_durations"] = result
        print(kind, "all_durations", json.dumps(result), flush=True)
    return results


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    manifest = json.loads((SERVICE / "feature_schema_v1.json").read_text(encoding="utf8"))
    args.output.mkdir(parents=True, exist_ok=False)
    start = perf_counter()
    with threadpool_limits(limits=2):
        results = {kind: validation(args.data, args.output, kind, manifest)
                   for kind in ("daily", "session")}
    results["wall_seconds"] = perf_counter() - start
    (args.output / "validation.json").write_text(json.dumps(results, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
