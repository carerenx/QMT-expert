import numpy as np
import pandas as pd

from backtest.fiber_peak_budget import Observe, audit
from Stragety.MiniQMT_Stragety.DayT.DayT_v0707_PeakBudget import PeakBudget, affordable_trim


def test_round_trip_budget():
    assert affordable_trim(100, 9000, 87, 100) == 0
    assert affordable_trim(600, 1300, 87, 100) == 0
    assert affordable_trim(600, 1400, 87, 100) == 100
    assert affordable_trim(600, 2800, 87, 100) == 200
    assert affordable_trim(700, 9000, 87, 100) == 300
    assert affordable_trim(600, 1400, 87, 105) == 0


def test_adjusted_peak_and_limit_retry():
    policy = PeakBudget([87])
    for _ in range(10):
        policy.close(174, 200, True, True, 200)
    assert policy.orders(0, [0], [600], [2800], 87) == [-200]
    policy.close(190, 200, True, True, 200)
    assert policy.orders(0, [100], [500], [11000], 95) == [-100]
    policy.close(165, 200, True, False, 200)
    assert policy.orders(0, [-500], [500], [11000], 82) == [-500]


def test_release_observes_partial_fill_and_window_offset():
    policy = Observe()
    for _ in range(10):
        policy.close(87, 100, True, True, 100)
    assert policy.orders(2, [0], [600], [0], 87) == [-300]
    policy.close(101, 100, True, True, 101)
    policy.orders(3, [100], [400], [11000], 101)
    row = {}
    base = np.full(22 * 240 + 1, 100.)
    curve = base.copy()
    curve[480] = 90
    curve[-1] = 85
    trades = pd.DataFrame(columns=['day','quantity'])
    b = dict(days=list(range(24)), close=np.ones((24, 1)), div=np.zeros(24))
    b['close'][23, 0] = 1.1
    b['div'][4] = .05
    audit(row, policy, trades, b, 2, 24, base, curve)
    assert row['short'] == 100
    assert row['missing'] == 200
    assert row['gap'] == -.1
    assert np.isclose(row['change20'], -.05)
    assert np.isclose(row['exposure20'], -.30)
