"""Offline Phase 2 experiment. Personal history never includes the current interval."""
from argparse import ArgumentParser
from pathlib import Path
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from models.train_models import SESSION_LIMIT
from preprocessing.prepare_features import CUTS, EPOCH, FEATURES, daily, read_columns, require, session


EXTRA = {
    "daily": ["login_deviation", "after_hours_deviation", "prior_active_days"],
    "session": ["duration_deviation", "clock_distance_minutes", "log_gap_minutes"],
}


def daily_history(rows):
    ordered = rows.sort_values(["user", "day"]).copy()
    ordered["date"] = EPOCH + pd.to_timedelta(ordered.day, unit="D")
    history = ordered.groupby("user").rolling("28D", on="date", closed="left")
    counts = history[FEATURES["daily"]].sum()
    days = history["login_count"].count().to_numpy()
    means = counts.to_numpy() / np.maximum(days[:, None], 1)
    deviations = ordered[FEATURES["daily"]].to_numpy() - means
    ordered["login_deviation"] = deviations[:, 0]
    ordered["after_hours_deviation"] = deviations[:, 1]
    ordered["prior_active_days"] = days
    complete = ordered.day.ge(5 + 28) & (days >= 5)
    ordered.loc[~complete, EXTRA["daily"]] = np.nan
    return ordered[EXTRA["daily"]].reindex(rows.index)


def session_history(rows):
    # Build profiles at each logout, then find the last logout strictly before login.
    completed = rows.sort_values(["user", "endtime", "sessionid"]).copy()
    rolling = completed.groupby("user").rolling(10, min_periods=5)
    completed["median_duration"] = rolling.duration_minutes.median().to_numpy()
    completed["mean_sin"] = rolling.start_sin.mean().to_numpy()
    completed["mean_cos"] = rolling.start_cos.mean().to_numpy()
    profiles = completed[["user", "endtime", "median_duration", "mean_sin", "mean_cos"]]
    current = rows[["user", "starttime", *FEATURES["session"]]].copy()
    current["row_index"] = rows.index
    matched = pd.merge_asof(current.sort_values("starttime"), profiles.sort_values("endtime", kind="stable"),
                            by="user", left_on="starttime", right_on="endtime",
                            allow_exact_matches=False).set_index("row_index")
    gap = (matched.starttime - matched.endtime) / 60
    require(gap.dropna().gt(0).all(), "Non-prior logout")
    cross = matched.start_sin * matched.mean_cos - matched.start_cos * matched.mean_sin
    dot = matched.start_cos * matched.mean_cos + matched.start_sin * matched.mean_sin
    distance = np.abs(np.arctan2(cross, dot)) * 720 / np.pi
    result = pd.DataFrame({
        "duration_deviation": matched.duration_minutes - matched.median_duration,
        "clock_distance_minutes": distance,
        "log_gap_minutes": np.log1p(gap),
    })
    defined = np.hypot(matched.mean_sin, matched.mean_cos) > 1e-10
    result.loc[~defined] = np.nan
    return result.reindex(rows.index)


def prepare(raw, reference, output, kind):
    prefix = "day" if kind == "daily" else "session"
    data = read_columns(raw / f"{prefix}-r5.2.csv.gz", kind, include_user=True)
    data = data.loc[data.day.lt(CUTS[1])].copy()
    if kind == "daily":
        rows = daily(data, last_day=CUTS[1] - 1)
    else:
        rows = session(data)
    rows = rows.reset_index(drop=True)
    original = pd.read_parquet(reference / f"{kind}_features.parquet")
    labels = pd.read_parquet(reference / f"{kind}_evaluation.parquet")
    eligible = labels.partition.isin(["train", "validation"])
    expected = labels.loc[eligible].reset_index(drop=True)
    pd.testing.assert_frame_equal(original.loc[eligible].reset_index(drop=True), rows[FEATURES[kind]])
    require(rows.day.eq(expected.day).all() and rows.insider.eq(expected.scenario).all(),
            "Reference labels do not align")
    if kind == "session":
        rows = rows.loc[rows.duration_minutes.le(SESSION_LIMIT)]
    features = rows[FEATURES[kind]]
    extra = daily_history(rows) if kind == "daily" else session_history(rows)
    require(extra.isna().all(axis=1).eq(extra.isna().any(axis=1)).all(), "Partial history")
    require(np.isfinite(extra.dropna().to_numpy()).all(), "Nonfinite history")
    if kind == "session":
        require(extra.clock_distance_minutes.dropna().between(0, 720).all(), "Invalid clock distance")
    features = features.join(extra).reset_index(drop=True)
    labels = expected.loc[rows.index].reset_index(drop=True)
    for name, table in [("features", features), ("evaluation", labels)]:
        path = output / f"{kind}_{name}.parquet"
        table.to_parquet(path, index=False, compression="zstd")
        pd.testing.assert_frame_equal(table, pd.read_parquet(path))
    available = features[EXTRA[kind]].notna().all(axis=1)
    for split in ["train", "validation"]:
        subset = labels.partition.eq(split)
        print(kind, split, int(subset.sum()), "with history", int((subset & available).sum()),
              "positives with history", int((subset & available & labels.positive).sum()), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    for kind in ("daily", "session"):
        prepare(args.raw, args.reference, args.output, kind)
