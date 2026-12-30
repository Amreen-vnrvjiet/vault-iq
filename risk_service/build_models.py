"""Reproduce the selected CPU bundles from local CERT archives, without scoring the test split."""
from argparse import ArgumentParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from threadpoolctl import threadpool_limits

from models.train_models import SEED, SERVICE, SESSION_LIMIT, TRAIN_ROWS, evaluate, fit, load_data
from preprocessing.prepare_features import check_mapping, prepare
from risk_engine.engine import RiskEngine
from risk_engine.prepare_artifacts import package_bundle


def build(raw, destination):
    sources = {"daily": raw / "day-r5.2.csv.gz", "session": raw / "session-r5.2.csv.gz"}
    for path in sources.values():
        if not path.is_file():
            raise FileNotFoundError(f"Required local archive missing: {path.name}")
    if destination.exists():
        raise FileExistsError("Choose a new model directory to preserve existing artifacts")
    manifest = json.loads((SERVICE / "feature_schema_v1.json").read_text(encoding="utf8"))
    destination.parent.mkdir(parents=True, exist_ok=True)
    check_mapping()
    with TemporaryDirectory(dir=destination.parent) as temp, threadpool_limits(limits=2):
        prepared = Path(temp)
        for kind, path in sources.items():
            print("Preparing", kind, flush=True)
            prepare(path, kind, prepared)
        destination.mkdir(exist_ok=False)
        for kind in sources:
            x, labels = load_data(prepared, kind, manifest)
            eligible = labels.partition.isin(["train", "validation"])
            if kind == "session":
                eligible &= x.duration_minutes.le(SESSION_LIMIT)
            normal = eligible & labels.partition.eq("train") & ~labels.positive
            valid = eligible & labels.partition.eq("validation")
            sample = x[normal].sample(n=TRAIN_ROWS, random_state=SEED)
            model = fit(sample)
            result, _ = evaluate(model, x[valid], labels[valid])
            model.update(threshold=result["threshold"], model_version=f"{kind}-iforest-v1",
                         granularity=kind, feature_schema_version="v1", contract_version="2.0",
                         calibration="training midrank percentile of negative score_samples",
                         seed=SEED, feature_spec=manifest[kind], partitions=manifest["partitions"],
                         session_limit_minutes=SESSION_LIMIT if kind == "session" else None)
            package_bundle(kind, model, sample, destination)
            print(kind, "validation threshold", result["threshold"], flush=True)
    RiskEngine(destination)
    print("Both CPU models are ready for local use.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path, help="Folder containing both original compressed archives")
    parser.add_argument("--output", type=Path, default=SERVICE / "data/api-v1")
    args = parser.parse_args()
    build(args.raw, args.output)
