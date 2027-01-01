"""Convert validated v2 event windows into the original CERT feature order."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

from models.train_models import SESSION_LIMIT
from preprocessing.prepare_features import FEATURES, LIVE_ZONE, after_hours, session_features


IST = ZoneInfo(LIVE_ZONE)


def instant(value):
    return datetime.fromisoformat(value)


def validate_events(events):
    if len({event["event_id"] for event in events}) != len(events):
        raise ValueError("Duplicate event in history window")
    return [instant(event["event_time"]) for event in events]


def daily_features(window, requested):
    if window is None:
        return None
    midnight = requested.astimezone(IST).replace(hour=0, minute=0, second=0, microsecond=0)
    start, end = instant(window["window_start"]), instant(window["window_end"])
    if start != midnight - timedelta(days=1) or end != midnight:
        raise ValueError("Expected the previous completed IST day")
    events = window["events"]
    if not events:
        return None
    times = validate_events(events)
    if any(not start <= value < end for value in times):
        raise ValueError("Daily event outside the completed day")
    logins = [value for event, value in zip(events, times) if event["event_type"] == "LOGIN_SUCCESS"]
    outside = int(after_hours(pd.DatetimeIndex(logins)).sum()) if logins else 0
    return pd.DataFrame([[len(logins), outside]], columns=FEATURES["daily"], dtype="int32")


def session_vector(window, requested, current_id):
    if window is None:
        return None
    start, end = instant(window["window_start"]), instant(window["window_end"])
    events = window["events"]
    times = validate_events(events)
    if not start < end <= requested or len(events) < 2:
        raise ValueError("Expected a completed prior session")
    if times[0] != start or times[-1] != end or times != sorted(times):
        raise ValueError("Session times must match ordered window boundaries")
    ids = {event["session_id"] for event in events}
    if len(ids) != 1 or current_id in ids:
        raise ValueError("Expected one prior session ID")
    types = [event["event_type"] for event in events]
    terminal = {"LOGOUT", "SESSION_EXPIRED"}
    if (types[0] != "LOGIN_SUCCESS" or types.count("LOGIN_SUCCESS") != 1
            or types[-1] not in terminal or sum(t in terminal for t in types) != 1):
        raise ValueError("Expected one successful login and one terminal event")
    if types[-1] == "SESSION_EXPIRED":
        return None
    duration = (end - start).total_seconds() / 60
    if duration > SESSION_LIMIT:
        raise ValueError("Session exceeds the configured lifetime")
    local = start.astimezone(IST)
    vector = session_features(duration, local.hour * 60 + local.minute)
    return pd.DataFrame([vector], columns=FEATURES["session"], dtype="float64")
