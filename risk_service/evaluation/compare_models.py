"""Freeze validation choices, score the held-out period and save the benchmark."""
from argparse import ArgumentParser
import ctypes
from importlib.metadata import version
import json
from pathlib import Path
import sys
from time import perf_counter

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import precision_recall_curve, roc_curve
from threadpoolctl import threadpool_limits

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from models.train_models import (FPR_LIMIT, SEED, SERVICE, SESSION_LIMIT, TRAIN_ROWS,
                                 evaluate, fit, load_data, score)


COMPARISON_ROWS = 4_000
SELECTED = {"daily": "full", "session": "within_ttl"}


def peak_memory_mib():
    if sys.platform == "win32":
        # PROCESS_MEMORY_COUNTERS begins with two DWORDs followed by SIZE_T counters.
        counters = (ctypes.c_size_t * 10)()
        counters[0] = ctypes.sizeof(counters)
        process = ctypes.c_void_p(-1)
        if not ctypes.windll.psapi.GetProcessMemoryInfo(process, ctypes.byref(counters), counters[0]):
            raise ctypes.WinError()
        return counters[1] / 2**20
    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (2**20 if sys.platform == "darwin" else 1024)


def latency(bundle, frame):
    row = frame.iloc[:1]
    score(bundle, row)
    timings = []
    for _ in range(50):
        start = perf_counter()
        score(bundle, row)
        timings.append((perf_counter() - start) * 1000)
    return {"median_ms": float(np.median(timings)), "p95_ms": float(np.percentile(timings, 95))}


def prepare_models(data, source, destination, kind, manifest, validation):
    x, labels = load_data(data, kind, manifest)
    train = labels.partition.eq("train") & ~labels.positive
    valid = labels.partition.eq("validation")
    if kind == "session":
        eligible = x.duration_minutes.le(SESSION_LIMIT)
        train &= eligible
        valid &= eligible
    entry = validation[kind][SELECTED[kind]]
    primary = joblib.load(source / f"{kind}_{SELECTED[kind]}.joblib")
    primary.update(threshold=entry["threshold"], model_version=f"{kind}-iforest-v1",
                   granularity=kind, feature_schema_version="v1", contract_version="2.0",
                   calibration="training midrank percentile of negative score_samples",
                   seed=SEED, feature_spec=manifest[kind], partitions=manifest["partitions"],
                   session_limit_minutes=SESSION_LIMIT if kind == "session" else None)
    path = destination / f"{kind}_isolation_forest.joblib"
    joblib.dump(primary, path, compress=3)
    restored = joblib.load(path)
    probe = x[valid].iloc[:100]
    np.testing.assert_array_equal(score(primary, probe), score(restored, probe))
    if restored["features"] != list(x) or restored["train_rows"] != TRAIN_ROWS:
        raise ValueError("Unexpected model configuration")
    models = {"isolation_forest": restored}
    # Both comparison methods see exactly the same normal sample and held-out rows.
    sample = x[train].sample(n=COMPARISON_ROWS, random_state=SEED)
    for algorithm in ("iforest", "lof"):
        comparison = fit(sample, algorithm)
        result, _ = evaluate(comparison, x[valid], labels[valid])
        comparison["threshold"] = result["threshold"]
        models[algorithm + "_4k"] = comparison
        validation[kind][algorithm + "_4k"] = result
    return models


def benchmark(data, destination, kind, manifest, models):
    x, labels = load_data(data, kind, manifest)
    mask = labels.partition.eq("test")
    if kind == "session":
        mask &= x.duration_minutes.le(SESSION_LIMIT)
    frame, truth = x[mask], labels[mask]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5), layout="constrained")
    results = {}
    for name, bundle in models.items():
        result, values = evaluate(bundle, frame, truth, bundle["threshold"])
        result.update(fit_seconds=bundle["fit_seconds"], train_rows=bundle["train_rows"],
                      single_row=latency(bundle, frame))
        results[name] = result
        print(kind, name, json.dumps(result), flush=True)
        fpr, tpr, _ = roc_curve(truth.positive, values)
        precision, recall, _ = precision_recall_curve(truth.positive, values)
        axes[0].plot(fpr, tpr, label=f"{name} ({result['roc_auc']:.3f})")
        axes[1].plot(recall, precision, label=f"{name} ({result['ap']:.4f})")
    axes[0].plot([0, 1], [0, 1], "--", color="gray", label="Chance")
    axes[1].axhline(truth.positive.mean(), color="gray", linestyle="--", label="Positive prevalence")
    axes[0].set(xlabel="False-positive rate", ylabel="Recall", title="ROC AUC")
    axes[1].set(xlabel="Recall", ylabel="Precision", title="Average precision")
    for axis in axes:
        axis.legend(fontsize=8)
        axis.grid(alpha=0.2)
    fig.suptitle(f"CERT r5.2 {kind} | Held-out test | {len(truth):,} rows")
    fig.savefig(destination / f"{kind}_curves.png", dpi=160)
    plt.close(fig)
    if kind == "session":
        # Report the out-of-scope cohort separately without changing the operating point.
        full = labels.partition.eq("test")
        extra = full & ~mask
        extended = models["isolation_forest"]
        result, _ = evaluate(extended, x[extra], labels[extra], extended["threshold"])
        results["over_480_minutes"] = result
    return results


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("validation", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    start = perf_counter()
    peak_memory_mib()
    manifest = json.loads((SERVICE / "feature_schema_v1.json").read_text(encoding="utf8"))
    validation = json.loads((args.validation / "validation.json").read_text(encoding="utf8"))
    report = {
        "dataset": "CERT r5.2", "selected": SELECTED, "seed": SEED,
        "partitions": manifest["partitions"], "session_limit_minutes": SESSION_LIMIT,
        "validation_fpr_ceiling": FPR_LIMIT, "validation": validation,
        "packages": {key: version(key) for key in ("numpy", "pandas", "scikit-learn", "joblib")},
        "threshold_policy": "Maximum validation recall at FPR <= 1%, highest threshold on ties",
        "calibration": "Training midrank percentile of negative score_samples, not a probability",
        "test": {},
    }
    with threadpool_limits(limits=2):
        models = {kind: prepare_models(args.data, args.validation, args.output, kind, manifest, validation)
                  for kind in SELECTED}
        for kind in SELECTED:
            report["test"][kind] = benchmark(args.data, args.output, kind, manifest, models[kind])
            (args.output / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    report["wall_seconds"] = perf_counter() - start
    report["peak_memory_mib"] = peak_memory_mib()
    (args.output / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print("Wall time", report["wall_seconds"], "Peak MiB", report["peak_memory_mib"])


if __name__ == "__main__":
    main()
