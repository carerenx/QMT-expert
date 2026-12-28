from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from backtest.fiber_cost_reserve import CostReserve, ReentryLoss, affordable_sale, legs


def test_cumulative_budget_and_exit_priority():
    cycle = ReentryLoss()
    cycle.cost = 124.27
    policy = CostReserve(cycle, affordable_sale, [110., 122., 100.], .05)
    cycle.close(110., 0, True, True, 0)
    assert policy.orders(0, [0], [300], [3675.61], 110.) == [-100]
    cycle.close(122., 0, True, True, 0)
    assert policy.orders(1, [0], [200], [14621.03], 122.) == [-100]
    cycle.close(100., 150., True, False, 150.)
    assert policy.orders(2, [-200], [200], [14621.03], 100.) == [-200]
    assert policy.active == {0, 1}


def test_dividend_adjusted_anchor_and_outstanding_lots():
    cycle = SimpleNamespace(limit=100, price=100., cost=120., orders=lambda *a: [-100])
    seen = []
    policy = CostReserve(cycle, lambda *a: seen.append(a) or 100, [90., 90.], .05)
    policy.orders(0, [0], [300], [5000], 92.)
    policy.orders(1, [0], [200], [14100], 92.)
    assert seen[1] == (100, 100, 14100, 92., 108., .05)


def test_open_to_open_split_counts_dividend_and_trade_cost_once():
    b = dict(days=['d1','d2'], open=np.array([[10.]*6, [12.]*6]),
             close=np.array([[11.],[15.]]), div=np.array([0., .5]))
    fills = pd.DataFrame(dict(day=['d1','d2'], quantity=[-100,100], price=[9.99,12.01], fee=[5.,5.]))
    held, pnl, cost = legs(b, 0, 2, fills)
    assert list(held) == [100,200]
    assert list(pnl) == [250,600]
    assert cost == pytest.approx(-12.)
