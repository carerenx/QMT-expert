import numpy as np
import pandas as pd
import pytest

from backtest.fiber_account_rebuild import Allocation, RULES, assess, trend, breakout, budget


@pytest.mark.parametrize('signal', [trend, breakout, budget])
def test_only_prior_closes_and_start_offset(signal):
    h = pd.Series(np.arange(1., 151.))
    expected = signal(h, 9)
    h.iloc[89:] = .01
    actual = signal(h, 9)
    assert len(actual) == 82
    np.testing.assert_array_equal(expected[:21], actual[:21])


def test_breakout_excludes_current_close_and_trails():
    h = pd.Series([10.]*60+[10.1, 10.2, 7., 8., 11.])
    np.testing.assert_array_equal(breakout(h, 0), [0,1,1,0,0,1])
    assert breakout(h, 4)[0] == 0


def test_trend_three_levels():
    h = pd.Series(np.arange(1., 61.))
    assert trend(h, 0)[0] == 1.
    h.iloc[-1] = 20
    assert trend(h, 0)[0] == .5
    assert trend(pd.Series([10.]*60), 0)[0] == 0.


def test_volatility_rebalances_from_account_start():
    h = pd.Series([10.]*85)
    h.iloc[80] = 20.
    weights = budget(h, 2)
    assert weights[0] == 1. and 0 < weights[20] < 1.
    assert np.isnan(weights[1:20]).all()


def test_orders_respect_cash_and_do_not_repeat_skipped_days():
    a = Allocation([1.,.5,0.,np.nan], 4)
    assert a.orders(4, [100], [200], [1500], 10) == [100]
    assert a.orders(5, [100], [200], [1500], 10) == [-100]
    assert a.orders(6, [100], [200], [1500], 10) == [-200]
    assert a.orders(7, [100], [200], [1500], 10) == [0]


def test_equal_weight_per_stock_and_outlier_veto():
    rows = []
    for name in RULES:
        for slip in (1,3):
            for code in range(5):
                for start in ([0,1] if code == 0 else [0]):
                    annual = .5 if name != 'v0652' and code == 0 else 0.
                    rows.append(dict(version=name, slip=slip, code=code, start=start,
                                     annual=annual, net=annual, trades=1, dd=.35))
    summary, _ = assess(pd.DataFrame(rows))
    row = summary.query("version == 'v0716' and slip == 1").iloc[0]
    assert row.gain == pytest.approx(.1)
    assert row.trimmed == 0 and not row.passed
    assert row.within35 == 1 and row.within25 == 0
