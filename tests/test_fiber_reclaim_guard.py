import numpy as np
import pandas as pd

from backtest.fiber_reclaim_guard import features
from Stragety.MiniQMT_Stragety.DayT.DayT_v0690_ReclaimGuard import guarded


def test_failure_cannot_retry_until_next_cycle():
    state = [0, 0, 0, 0, 0, 2, 0, 0, 0]
    prices = [100, 90, 100, 99, 101, 120, 80, 70, 80]
    plan, events = guarded(state, prices, [True]*9, True)
    assert plan == [0, 0, 2, 0, 0, 2, 0, 0, 2]
    assert events == [dict(entry=2, failure=3), dict(entry=8, failure=None)]
    assert guarded(state, prices, [True]*9, False)[0][3:5] == [2, 2]


def test_only_first_reclaim_is_eligible():
    prices = [100, 89, 100, 102]
    assert guarded([0]*4, prices, [True, True, False, True], True) == ([0]*4, [])


def test_two_closes_and_retest_have_distinct_entries():
    prices = [100, 89, 100, 102, 99, 100, 98]
    args = ([0]*7, prices, [True]*7, True)
    assert guarded(*args, 'two')[0] == [0, 0, 0, 2, 0, 0, 0]
    assert guarded(*args, 'retest')[0] == [0, 0, 0, 0, 0, 2, 0]


def test_volume_and_strength_exclude_execution_day():
    history = pd.Series(np.ones(82))
    history.iloc[80] = 1.2
    volume = np.ones((23, 240))
    volume[20] *= 2
    volume[21] *= 5
    b = dict(history=history, volume=volume, days=range(60, 83))
    ratio, strength = features(b, pd.Series(np.ones(82)))
    assert ratio[21] == 2
    assert np.isclose(strength[21], .2)
    assert np.isnan(ratio[20])
