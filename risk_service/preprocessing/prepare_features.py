"""Local Phase 1 review. Run with Python 3.11, pandas 3.0.2, NumPy 2.2.6 and pyarrow 24.0.0."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np
import pandas as pd


EPOCH = pd.Timestamp("2009-12-28")
LIVE_ZONE = "Asia/Kolkata"
CUTS = (310, 413)
PARTITIONS = ["train", "validation", "test"]
FEATURES = {
    "daily": ["login_count", "after_hours_login_count"],
    "session": ["duration_minutes", "start_sin", "start_cos"],
}
SOURCE = {
    "daily": ["user", "day", "starttime", "endtime", "insider", "n_logon",
              "n_workhourlogon", "n_afterhourlogon", "isweekend"],
    "session": ["sessionid", "day", "starttime", "endtime", "insider", "start_with",
                "end_with", "n_logon", "duration", "ses_start", "ses_end"],
}


def require(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def after_hours(utc_events):
    local = utc_events.tz_convert(LIVE_ZONE)
    clock = local - local.normalize()
    return ((local.dayofweek >= 5) | (clock < pd.Timedelta(hours=7, minutes=30))
            | (clock > pd.Timedelta(hours=17, minutes=30)))


def daily_counts(data):
    weekend = data.isweekend.eq(1)
    return pd.DataFrame({
        "login_count": data.n_logon,
        "after_hours_login_count": data.n_afterhourlogon.where(~weekend, data.n_logon),
    })


def session_features(duration, start_minute):
    angle = 2 * np.pi * start_minute / 1440
    return {"duration_minutes": duration, "start_sin": np.sin(angle), "start_cos": np.cos(angle)}


def read_columns(path, model, *, include_user=False):
    columns = SOURCE[model].copy()
    if include_user and "user" not in columns:
        columns.append("user")
    floating = {"duration", "ses_start", "ses_end", "starttime", "endtime"}
    types = {c: "float64" if c in floating else "int32" for c in columns}
    chunks = pd.read_csv(path, usecols=columns, dtype=types, chunksize=10000)
    data = pd.concat(chunks, ignore_index=True)
    require(np.isfinite(data.to_numpy()).all(), "Missing or nonfinite value in selected columns")
    require(data.insider.isin(range(5)).all(), "Unexpected scenario")
    require(data.day.between(5, 521).all(), "Unexpected day index")
    return data


def daily(data, last_day=521):
    require(not data.duplicated(["user", "day"]).any(), "Repeated user-day requires review")
    require((data.n_logon == data.n_workhourlogon + data.n_afterhourlogon).all(),
            "Logon counts disagree")
    require((data[["n_logon", "n_workhourlogon", "n_afterhourlogon"]] >= 0).all().all(),
            "Negative counts")
    windows = data[["day", "starttime", "endtime"]].drop_duplicates().sort_values("day")
    require(windows.day.tolist() == list(range(5, last_day + 1)), "Unexpected daily windows")
    for name, delta in [("starttime", 0), ("endtime", 1)]:
        local = pd.to_datetime(windows[name], unit="s", utc=True).dt.tz_convert("America/Halifax")
        expected = EPOCH + pd.to_timedelta(windows.day + delta, unit="D")
        require(local.dt.tz_localize(None).eq(expected).all(), "Daily midnight check failed")
    calendar = EPOCH + pd.to_timedelta(data.day, unit="D")
    require(data.isweekend.eq(calendar.dt.dayofweek.ge(5)).all(), "Weekend flag mismatch")
    counts = daily_counts(data)
    print("Weekend rows:", int(data.isweekend.sum()))
    print("Changed rows:", int(counts.after_hours_login_count.ne(data.n_afterhourlogon).sum()))
    return data.join(counts)


def session(data):
    require(data.sessionid.is_unique, "Repeated session ID requires review")
    require(data.start_with.isin([1, 2]).all() and data.end_with.isin([1, 2]).all(),
            "Unexpected session boundary code")
    # The source clock matches the CSV wall times when decoded without an offset.
    for boundary in ["start", "end"]:
        stamp = pd.to_datetime(data[boundary + "time"], unit="s")
        minute = stamp.dt.hour * 60 + stamp.dt.minute
        require(np.allclose(minute, data["ses_" + boundary] * 60, rtol=0, atol=1e-7),
                "Session clock check failed")
        if boundary == "start":
            require((stamp.dt.normalize() - EPOCH).dt.days.eq(data.day).all(), "Session day mismatch")
    require(np.allclose(data.endtime - data.starttime, 60 * data.duration, rtol=0, atol=0.001),
            "Duration mismatch")
    valid = data.loc[data.start_with.eq(1) & data.end_with.eq(1)].copy()
    require(valid.n_logon.eq(1).all() and valid.duration.gt(0).all(), "Invalid explicit session")
    crosses = pd.Series(False, index=valid.index)
    for cut in CUTS:
        boundary = (EPOCH + pd.Timedelta(days=cut)).timestamp()
        crosses |= (valid.starttime < boundary) & (valid.endtime >= boundary)
    print("Excluded non-explicit sessions:", len(data) - len(valid))
    print("Excluded boundary crossings:", int(crosses.sum()))
    # Daily boundaries match Halifax. Avoid ambiguous or skipped local hours
    # when comparing source wall-clock duration to live elapsed UTC time.
    clock_change = pd.Series(False, index=valid.index)
    for date, hour in [("2010-03-14", 2), ("2010-11-07", 1), ("2011-03-13", 2)]:
        begin = (pd.Timestamp(date) + pd.Timedelta(hours=hour)).timestamp()
        clock_change |= (valid.starttime < begin + 3600) & (valid.endtime >= begin)
    print("Excluded clock-change intervals:", int(clock_change.sum()))
    valid = valid.loc[~(crosses | clock_change)].copy()
    start_minute = np.rint(valid.ses_start * 60)
    return valid.assign(**session_features(valid.duration, start_minute))


def prepare(path, model, destination):
    data = read_columns(path, model)
    data = daily(data) if model == "daily" else session(data)
    names = FEATURES[model]
    require(set(names).isdisjoint({"day", "user", "starttime", "endtime", "sessionid", "insider"}),
            "Metadata in feature list")
    features = data[names].reset_index(drop=True)
    labels = data[["day", "insider"]].reset_index(drop=True).rename(columns={"insider": "scenario"})
    labels["positive"] = labels.scenario.ne(0)
    labels["partition"] = pd.cut(labels.day, [4, CUTS[0] - 1, CUTS[1] - 1, 521], labels=PARTITIONS)
    require(labels.partition.notna().all(), "Missing partition")
    for partition in PARTITIONS:
        mask = labels.partition.eq(partition)
        require(labels.loc[mask, "positive"].nunique() == 2, "A partition lacks one class")
        print(model, partition, len(labels[mask]), "normal", int((~labels.positive & mask).sum()),
              "positive", int((labels.positive & mask).sum()))
    train = features[labels.partition.eq("train") & ~labels.positive]
    print("Normal training rows only, distinct values:", train.nunique().to_dict())
    print("Normal training rows only, medians:", train.median().to_dict())
    if model == "daily":
        print("Most common pair share:", train.value_counts(normalize=True).iloc[0])
        print("Distinct pairs:", len(train.drop_duplicates()))
    for purpose, table in [("features", features), ("evaluation", labels)]:
        target = destination / f"{model}_{purpose}.parquet"
        table.to_parquet(target, index=False, compression="zstd")
        pd.testing.assert_frame_equal(table, pd.read_parquet(target))
        print(target.name, target.stat().st_size, "bytes, round trip passed")


def check_mapping():
    # Friday cutoffs, Saturday and Sunday daytime, then Monday just after local midnight.
    events = pd.to_datetime(["2026-12-25 01:59:59", "2026-12-25 02:00:00",
                             "2026-12-25 12:00:00", "2026-12-25 12:00:01",
                             "2026-12-26 03:30:00", "2026-12-27 03:30:00",
                             "2026-12-27 18:30:00"], utc=True)
    flags = after_hours(events)
    np.testing.assert_array_equal(flags, [True, False, False, True, True, True, True])
    np.testing.assert_array_equal(events.tz_convert(LIVE_ZONE).dayofweek, [4, 4, 4, 4, 5, 6, 0])
    sample = pd.DataFrame({"n_logon": [4, 1, 1, 1], "n_afterhourlogon": [2, 0, 0, 1],
                           "isweekend": [0, 1, 1, 0]})
    np.testing.assert_array_equal(daily_counts(sample).after_hours_login_count,
                                  [flags[:4].sum(), *flags[4:]])
    # Synthetic explicit login at 23:59:30, logout next day at 00:01:00.
    offline = session_features(1.5, 1439)
    start = pd.Timestamp("2026-12-27 23:59:30")
    end = pd.Timestamp("2026-12-28 00:01:00")
    mapped = session_features((end - start).total_seconds() / 60, start.hour * 60 + start.minute)
    np.testing.assert_allclose(list(offline.values()), list(mapped.values()))
    print("Synthetic IST boundaries, weekends and overnight session passed")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path, help="Directory holding the two compressed archives")
    parser.add_argument("output", type=Path, help="New local directory outside version control")
    args = parser.parse_args()
    check_mapping()
    args.output.mkdir(parents=True, exist_ok=False)
    for model, prefix in [("daily", "day"), ("session", "session")]:
        prepare(args.raw / f"{prefix}-r5.2.csv.gz", model, args.output)
