from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from models.train_models import fit, score, select_threshold


def test_score_direction_and_ties():
    train = pd.DataFrame({"login_count": [1] * 90 + [2] * 9 + [8],
                          "after_hours_login_count": [0] * 99 + [7]})
    bundle = fit(train)
    values = score(bundle, train)
    assert values[-1] > values[0]
    assert np.all((values >= 0) & (values <= 1))
    assert np.all(values[:90] == values[0])
    with pytest.raises(ValueError):
        score(bundle, train[train.columns[::-1]])
    with pytest.raises(ValueError):
        score(bundle, train.astype(float).assign(login_count=np.nan))
    with pytest.raises(ValueError):
        score(bundle, train.assign(after_hours_login_count=10))


def test_threshold_keeps_tied_scores_together():
    values = np.array([0.99, 0.95, 0.95, 0.95] + [0.2] * 98)
    labels = np.array([True, True] + [False] * 100)
    assert select_threshold(labels, values) == 0.99
