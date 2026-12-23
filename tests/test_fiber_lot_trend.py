import numpy as np
import pandas as pd
import pytest

from backtest.fiber_lot_trend import components, proceeds
from Stragety.MiniQMT_Stragety.DayT.DayT_v0692_LotTrend import LotTrend


def test_capacity_is_locked_before_partial_fill_and_retested():
    policy = LotTrend('selective', [False, False, True])
    assert policy.orders(0, [300], [200], None, None) == [300]
    assert policy.orders(1, [500], [300], None, None) == [200]
    assert policy.orders(2, [400], [500], None, None) == [400]
    assert policy.orders(2, [-900], [900], None, None) == [-900]


def test_partial_exit_does_not_unlock_more_shares():
    policy = LotTrend('locked', [False]*4)
    policy.orders(0, [0], [200], None, None)
    policy.close(100, 90, False, True, 0)
    assert policy.orders(1, [400], [100], None, None) == [100]
    policy.close(100, 90, False, True, 0)
    assert policy.orders(2, [400], [0], None, None) == [400]
    policy.close(101, 0, True, True, 0)
    assert policy.orders(3, [600], [0], None, None) == [400]


def test_weak_signal_still_allows_restoring_base():
    policy = LotTrend('all', [False])
    assert policy.orders(0, [600], [0], None, None) == [200]


def test_only_extra_filled_lots_count():
    assert components(0, 100, 300) == (0, 0)
    assert components(100, 500, 300) == (100, 200)
    assert components(400, 500, 300) == (0, 100)


def test_reverse_only_blocks_new_lots_on_strong_days():
    policy = LotTrend('reverse', [True, True, False])
    assert policy.orders(0, [100], [200], None, None) == [100]
    assert policy.orders(1, [100], [300], None, None) == [0]
    assert policy.orders(2, [100], [300], None, None) == [100]


def test_partial_sale_and_dividends_are_allocated_once():
    b = dict(days=['a','b'], div=np.array([.1,.2]), open=np.array([[10],[12]]),
             close=np.array([[9],[11]]))
    trades = pd.DataFrame([('a',100,9,5,300), ('b',-100,12,6,200)],
                          columns=['day','quantity','price','fee','shares'])
    change, remaining = proceeds(b, trades, 0, 2, 569)['a']
    assert remaining == pytest.approx(2/3)
    assert change == pytest.approx(11.94/3+22/3+.2-9.05)
