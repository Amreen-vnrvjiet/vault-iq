"""Package the Phase 2 models with domain checks without fitting new models."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys

import joblib
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from models.train_models import SERVICE, SESSION_LIMIT, load_data, score


def package_bundle(kind, bundle, sample, output):
    filename = f"{kind}_isolation_forest.joblib"
    # Confirm the reconstructed sample against the saved calibration before using its bounds.
    np.testing.assert_array_equal(np.sort(-bundle["estimator"].score_samples(sample)), bundle["reference"])
    # A small deterministic background of model inputs only, never user IDs or labels.
    bundle["shap_background"] = sample.sample(n=16, random_state=bundle["seed"]).to_numpy(dtype=float)
    if kind == "daily":
        bundle["support"] = {"pairs": sorted(set(map(tuple, sample.to_numpy().tolist())))}
    else:
        minutes = np.rint(np.arctan2(sample.start_sin, sample.start_cos) * 720 / np.pi).astype(int)
        bundle["support"] = {
            "start_minutes": sorted(set((minutes % 1440).tolist())),
            "duration_range": [float(sample.duration_minutes.min()), float(sample.duration_minutes.max())],
        }
    joblib.dump(bundle, output / filename, compress=3)
    probe = sample.iloc[:100]
    np.testing.assert_array_equal(score(bundle, probe), score(joblib.load(output / filename), probe))
    print(kind, "training reference and reloaded scores verified")


def package(kind, prepared, baseline, output, manifest):
    bundle = joblib.load(baseline / f"{kind}_isolation_forest.joblib")
    x, labels = load_data(prepared, kind, manifest)
    mask = labels.partition.eq("train") & ~labels.positive
    if kind == "session":
        mask &= x.duration_minutes.le(SESSION_LIMIT)
    sample = x[mask].sample(n=bundle["train_rows"], random_state=bundle["seed"])
    package_bundle(kind, bundle, sample, output)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    manifest = json.loads((SERVICE / "feature_schema_v1.json").read_text(encoding="utf8"))
    args.output.mkdir(parents=True, exist_ok=False)
    for kind in ("daily", "session"):
        package(kind, args.prepared, args.baseline, args.output, manifest)
