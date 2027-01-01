from pathlib import Path
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from preprocessing.personal_history import daily_history, session_history
from preprocessing.prepare_features import session_features


def test_daily_history_boundaries_and_user_isolation():
    rows = pd.DataFrame({
        "user": [1, 1, 1, 1, 1, 1, 2, 1, 1],
        "day": [11, 12, 13, 14, 15, 16, 17, 40, 41],
        "login_count": [99, 1, 2, 3, 4, 5, 99, 7, 8],
        "after_hours_login_count": [0, 1, 1, 1, 1, 1, 99, 0, 0],
    })
    history = daily_history(rows)
    np.testing.assert_allclose(history.iloc[7], [4, -1, 5])
    np.testing.assert_allclose(history.iloc[8], [3.8, -0.8, 5])
    assert history.iloc[:7].isna().all().all()


def test_session_history_overlaps_midnight_and_ten_session_limit():
    data = []
    for i in range(12):
        start = i * 86400 + 86340
        duration = 60 if i else 200
        data.append({"user": 1, "sessionid": i, "starttime": start,
                     "endtime": start + duration * 60, **session_features(duration, 1439)})
    target = 12 * 86400 + 60
    for n, user, end in [(12, 1, target), (13, 1, target + 60), (14, 2, target - 60)]:
        data.append({"user": user, "sessionid": n, "starttime": end - 600,
                     "endtime": end, **session_features(10, 800)})
    data.append({"user": 1, "sessionid": 15, "starttime": target,
                 "endtime": target + 5400, **session_features(90, 1)})
    rows = pd.DataFrame(data)
    history = session_history(rows)
    assert history.iloc[:5].isna().all().all()
    assert history.iloc[14].isna().all()
    np.testing.assert_allclose(history.iloc[15], [30, 2, np.log1p(1440 - 58)])
    pd.testing.assert_frame_equal(history.iloc[:12], session_history(rows.iloc[:12]))
