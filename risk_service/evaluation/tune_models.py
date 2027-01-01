"""Compare CPU Isolation Forest settings on validation only. No test scoring."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import roc_curve
from threadpoolctl import threadpool_limits

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from models.train_models import (SEED, SERVICE, SESSION_LIMIT, TRAIN_ROWS, fit, metrics,
                                 score, select_threshold)


SEEDS = (42, 17, 73)
SETTINGS = ((100, 256), (200, 256), (400, 256), (100, 1024))
LIMITS = (0.01, 0.02, 0.05)


def validation_data(directory, kind, manifest):
    # Keep row positions aligned and exclude test rows before sampling or scoring.
    labels = pd.read_parquet(directory / f"{kind}_evaluation.parquet")
    x = pd.read_parquet(directory / f"{kind}_features.parquet")
    fields = manifest[kind]["features_in_order"]
    if (len(x) != len(labels) or list(x) != [v["name"] for v in fields]
            or list(x.dtypes.astype(str)) != [v["dtype"] for v in fields]):
        raise ValueError("Unexpected feature schema or row count")
    eligible = labels.partition.isin(["train", "validation"])
    if kind == "session":
        eligible &= x.duration_minutes.le(SESSION_LIMIT)
    training = eligible & labels.partition.eq("train") & ~labels.positive
    validation = eligible & labels.partition.eq("validation")
    if labels.day[training].max() >= labels.day[validation].min():
        raise ValueError("Training and validation dates overlap")
    if not labels.positive[eligible].eq(labels.scenario[eligible].ne(0)).all():
        raise ValueError("Inconsistent labels")
    train = x[training].sample(n=TRAIN_ROWS, random_state=SEED)
    return train, x[validation], labels[validation]


def daily_ceiling(frame, labels):
    """Optimistic diagnostic with known labels. A score must treat identical pairs alike."""
    groups = frame.join(labels.positive).groupby(list(frame)).positive.agg(["size", "sum"])
    ceilings = {}
    for limit in LIMITS:
        budget = int((~labels.positive).sum() * limit)
        best = np.zeros(budget + 1, dtype=int)
        for total, positive in groups.itertuples(index=False):
            cost = total - positive
            if cost <= budget:
                best[cost:] = np.maximum(best[cost:], best[:budget + 1 - cost] + positive)
        ceilings[str(limit)] = int(best[-1])
    return ceilings


def check_stability(labels, values):
    """Use the earlier half for threshold choice and the later half for a drift check."""
    early = labels.day.le(361)
    fpr, recall, thresholds = roc_curve(labels.positive[early], values[early], drop_intermediate=False)
    results = {}
    for limit in LIMITS:
        # A zero-recall tie has no useful operating point. Report the highest finite
        # threshold as a diagnostic, without deploying it or changing the main policy.
        eligible = np.flatnonzero((fpr <= limit) & np.isfinite(thresholds))
        if not len(eligible):
            results[str(limit)] = None
            continue
        best = eligible[np.argmax(recall[eligible])]
        result = metrics(labels.positive[~early], values[~early], float(thresholds[best]))
        result["early_recall"] = float(recall[best])
        result["early_fpr"] = float(fpr[best])
        results[str(limit)] = result
    return results


def sweep(kind, train, frame, labels, destination):
    results = []
    for trees, max_samples in SETTINGS:
        for seed in SEEDS:
            start = perf_counter()
            bundle = fit(train, trees=trees, seed=seed, max_samples=max_samples)
            values = score(bundle, frame)
            points = {}
            for limit in LIMITS:
                threshold = select_threshold(labels.positive, values, limit)
                point = metrics(labels.positive, values, threshold)
                point["scenario_detections"] = {
                    str(s): int(((values >= threshold) & labels.scenario.eq(s)).sum())
                    for s in range(1, 5)
                }
                points[str(limit)] = point
            record = {"trees": trees, "max_samples": max_samples, "seed": seed,
                      "fit_seconds": bundle["fit_seconds"], "seconds": perf_counter() - start,
                      "points": points}
            results.append(record)
            print(kind, trees, max_samples, seed, [p["tp"] for p in points.values()],
                  "AP", round(points["0.01"]["ap"], 6), flush=True)
            if seed == SEED:
                bundle.update(model_version=f"{kind}-iforest-{trees}t-{max_samples}s-tuning",
                              seed=seed, granularity=kind, feature_schema_version="v1",
                              contract_version="2.0", threshold=points["0.01"]["threshold"],
                              thresholds={key: point["threshold"] for key, point in points.items()},
                              calibration="training midrank percentile of negative score_samples",
                              session_limit_minutes=SESSION_LIMIT if kind == "session" else None)
                path = destination / f"{kind}_{trees}_{max_samples}.joblib"
                joblib.dump(bundle, path, compress=3)
                probe = frame.iloc[:100]
                np.testing.assert_array_equal(score(bundle, probe), score(joblib.load(path), probe))
    return results


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    manifest = json.loads((SERVICE / "feature_schema_v1.json").read_text(encoding="utf8"))
    report = {"period": "validation", "training_rows": TRAIN_ROWS, "sample_seed": SEED,
              "session_limit_minutes": SESSION_LIMIT, "limits": LIMITS, "models": {},
              "early_validation_last_day": 361, "stability_seed_42": {}}
    start = perf_counter()
    with threadpool_limits(limits=2):
        for kind in ("daily", "session"):
            train, frame, labels = validation_data(args.data, kind, manifest)
            report["models"][kind] = sweep(kind, train, frame, labels, args.output)
            if kind == "daily":
                report["daily_optimistic_max_tp"] = daily_ceiling(frame, labels)
            stability = {}
            for trees, samples in SETTINGS:
                name = f"{trees}_{samples}"
                bundle = joblib.load(args.output / f"{kind}_{name}.joblib")
                stability[name] = check_stability(labels, score(bundle, frame))
            report["stability_seed_42"][kind] = stability
            report["wall_seconds"] = perf_counter() - start
            (args.output / "tuning.json").write_text(json.dumps(report, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
