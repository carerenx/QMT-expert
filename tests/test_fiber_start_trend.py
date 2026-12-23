import pandas as pd
import pytest

from backtest.fiber_start_trend import compare
from Stragety.MiniQMT_Stragety.DayT.DayT_v0691_StartTrend import strong_start


def test_decision_excludes_first_day_and_future():
    history = pd.Series([1]*40+[2]*20+[.01, .02])
    assert strong_start(history, 60)
    assert strong_start(history.iloc[:60], 60)


def test_both_conditions_are_required():
    assert not strong_start(pd.Series([1]*60), 60)
    assert not strong_start(pd.Series([1]*40+[2]*19+[1]), 60)
    assert not strong_start(pd.Series([2]*40+[1]*19+[3]), 60)


def test_short_history_cannot_be_filled_from_future():
    with pytest.raises(ValueError):
        strong_start(pd.Series(range(61)), 59)


def test_random_comparison_preserves_allocation_per_start():
    data = pd.DataFrame(dict(account='fixed', slip=0, group='pool', start=[1,1,2],
                             strong=[True,False,False], base=[.6,.2,.3], cap=[.2,.2,.1],
                             hold=.05, base_dd=.4, cap_dd=.2, hold_dd=.1))
    compare(data)
    assert data.selected.tolist() == [.6,.2,.1]
    assert data.passive.tolist() == [.6,.05,.05]
    assert data.random_mean.tolist() == pytest.approx([.4,.2,.1])
    assert data.random_dd.tolist() == pytest.approx([.3,.3,.2])
