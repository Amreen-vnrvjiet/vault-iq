"""Compare personal-history candidates on the original validation population only."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluation.tune_models import SEEDS, check_stability
from models.train_models import FPR_LIMIT, SEED, TRAIN_ROWS, fit, metrics, score, select_threshold
from preprocessing.personal_history import EXTRA
from preprocessing.prepare_features import CUTS, FEATURES, require


def run(kind, data, baseline, destination):
    x = pd.read_parquet(data / f"{kind}_features.parquet")
    labels = pd.read_parquet(data / f"{kind}_evaluation.parquet")
    require(len(x) == len(labels) and list(x) == FEATURES[kind] + EXTRA[kind], "Invalid data")
    require(labels.day.lt(CUTS[1]).all() and labels.partition.isin(["train", "validation"]).all(),
            "Test or unknown period is outside this experiment")
    require(labels.day.lt(CUTS[0]).eq(labels.partition.eq("train")).all(), "Split mismatch")
    require(labels.positive.eq(labels.scenario.ne(0)).all(), "Evaluation label mismatch")
    ready = x[EXTRA[kind]].notna().all(axis=1)
    require(ready.eq(x[EXTRA[kind]].notna().any(axis=1)).all(), "Partial history")
    normal = labels.partition.eq("train") & ~labels.positive
    valid = labels.partition.eq("validation")
    frame = x[valid]
    truth = labels[valid]
    covered = ready[valid]
    original = joblib.load(baseline / f"{kind}_isolation_forest.joblib")
    fallback = score(original, frame[FEATURES[kind]])
    original_result = metrics(truth.positive, fallback, original["threshold"])
    sample = x[normal & ready].sample(n=TRAIN_ROWS, random_state=SEED)
    results = {
        "original": original_result, "available": int(covered.sum()),
        "fallback": int((~covered).sum()), "fallback_positives": int((~covered & truth.positive).sum()),
        "runs": [],
    }
    # A matched training sample separates the effect of the features from the change in cohort.
    variants = {"matched_base": [], **{name: [name] for name in EXTRA[kind]}, "all": EXTRA[kind]}
    for name, additions in variants.items():
        fields = FEATURES[kind] + additions
        for seed in SEEDS:
            model = fit(sample[fields], seed=seed)
            values = fallback.copy()
            values[covered.to_numpy()] = score(model, frame.loc[covered, fields])
            threshold = select_threshold(truth.positive, values)
            result = metrics(truth.positive, values, threshold)
            result.update(seed=seed, variant=name, features=fields, fit_seconds=model["fit_seconds"],
                          fallback_detected=int(((values >= threshold) & ~covered & truth.positive).sum()),
                          scenario_detections={str(n): int(((values >= threshold) & truth.scenario.eq(n)).sum())
                                               for n in range(1, 5)})
            result["later_validation"] = check_stability(truth, values)[str(FPR_LIMIT)]
            results["runs"].append(result)
            print(kind, name, seed, "TP", result["tp"], "FP", result["fp"],
                  "AP", round(result["ap"], 6), flush=True)
            if name == "all":
                budget_threshold = select_threshold(truth.positive, values, original_result["fpr"])
                result["original_alert_budget"] = metrics(truth.positive, values, budget_threshold)
                model.update(model_version=f"{kind}-history-experimental-{seed}", seed=seed,
                             granularity=kind, threshold=threshold,
                             calibration="training midrank percentile of negative score_samples",
                             fallback_version=original["model_version"], history_minimum=5,
                             history_window="28 prior days" if kind == "daily" else "10 prior logouts",
                             session_limit_minutes=original["session_limit_minutes"],
                             feature_schema_version="history-experimental-v1")
                path = destination / f"{kind}_history_{seed}.joblib"
                joblib.dump(model, path, compress=3)
                probe = frame.loc[covered, fields].iloc[:100]
                np.testing.assert_array_equal(score(model, probe), score(joblib.load(path), probe))
    return results


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    start = perf_counter()
    report = {"period": "validation", "training_rows": TRAIN_ROWS, "sample_seed": SEED,
              "fpr_ceiling": FPR_LIMIT, "models": {}}
    with threadpool_limits(limits=2):
        for kind in ("daily", "session"):
            report["models"][kind] = run(kind, args.data, args.baseline, args.output)
            report["wall_seconds"] = perf_counter() - start
            (args.output / "history_metrics.json").write_text(json.dumps(report, indent=2), encoding="utf8")
