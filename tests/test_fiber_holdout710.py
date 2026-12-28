import numpy as np
import pandas as pd
import pytest

from backtest.fiber_holdout710 import STARTS, assess, trend


def test_only_completed_closes_and_strict_three_day_comparison():
    history = pd.Series(np.ones(64))
    history.iloc[57] = .9
    # Index 59 sees the decline vs 56. Index 60 compares against 57, now flat.
    assert trend(history)[:2].tolist() == [True, False]
    history.iloc[60:] = 10
    assert trend(history)[0]


def sample():
    return pd.DataFrame([dict(code=i, start=start, slip=slip, base=.1, candidate=.11,
                              base_dd=.2, candidate_dd=.2)
                         for start in STARTS for slip in (0, 1) for i in range(10)])


def test_stock_pairing_and_drawdown_veto():
    data = sample()
    data.loc[data.start == STARTS[0], 'candidate'] = .12
    stats = assess(data)[1]
    assert stats['passed']
    for key in ('mean','low','high','trimmed'):
        assert stats[key] == pytest.approx(.015)
    data.loc[0,'candidate_dd'] = .21
    assert not assess(data)[1]['passed']


def test_concentrated_gain_fails_and_missing_pair_rejected():
    data = sample()
    data.loc[data.code >= 3, 'candidate'] = .1
    stats = assess(data)[1]
    assert stats['mean'] > 0 and stats['trimmed'] == 0 and not stats['passed']
    with pytest.raises(AssertionError):
        assess(data.iloc[:-1])
