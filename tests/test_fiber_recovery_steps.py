import pandas as pd
import numpy as np
import pytest

from backtest import fiber_recovery_steps as study
from Stragety.MiniQMT_Stragety.DayT.DayT_v0694_RecoverySteps import RecoverySteps, rising


def test_trend_uses_only_completed_sessions():
    prices = pd.Series([10]*59+[11, 5])
    assert rising(prices).tolist() == [True, False]
    assert rising(prices.iloc[:-1]).tolist() == [True]


def test_steps_do_not_reverse_or_restart():
    stock = [False]*60+[True, True, False, False, True, False]
    market = [False]*60+[True, False, False, True, True, False]
    policy = RecoverySteps('steps', stock, market)
    policy.close(50, 100, False, True, 0)
    policy.orders(0, [400], [0], None, None)
    policy.buy(50)
    policy.close(45, 0, True, True, 0)
    assert policy.orders(59, [0], [400], None, None) == [0]
    assert policy.orders(60, [0], [400], None, None) == [-200]
    assert policy.orders(61, [300], [200], None, None) == [100]
    assert policy.orders(62, [200], [300], None, None) == [0]
    assert policy.orders(63, [200], [300], None, None) == [0]
    assert policy.orders(64, [200], [300], None, None) == [200]
    assert policy.orders(65, [100], [500], None, None) == [100]
    assert policy.partial == policy.released == policy.triggers == 1


def test_delayed_fill_and_original_exit():
    policy = RecoverySteps('steps', [False]*70, [False]*70)
    policy.close(100, 95, False, True, 0)
    policy.orders(0, [300], [0], None, None)
    policy.close(100, 0, True, True, 0)
    policy.orders(5, [300], [0], None, None)
    policy.buy(100)
    policy.close(90, 0, True, True, 0)
    assert policy.orders(64, [0], [300], None, None) == [0]
    assert policy.orders(65, [0], [300], None, None) == [-100]
    policy.close(120, 0, True, True, 120)
    assert policy.orders(66, [200], [200], None, None) == [200]
    policy.close(95, 120, True, False, 120)
    assert policy.orders(67, [-400], [400], None, None) == [-400]


def test_attribution_carries_dividend_across_release_and_handles_idle_base(monkeypatch):
    b = dict(days=['a','b'], open=np.full((2,6), 10.), close=np.full((2,6), 12.),
             div=np.array([0.,1.]))
    idle = pd.DataFrame(columns=['day','price','shares','fee'])
    original = (pd.DataFrame({'net':[.3]}), idle, np.array([2000.,2600.]))
    monkeypatch.setattr(study.cost, 'run', lambda *a, **kw: original)
    fills = pd.DataFrame([dict(day='a', price=10., shares=100, fee=5.)])
    row = study.attribute(b, 0, 2, fills, {0:200}, np.array([2000.,2295.]))
    assert row['restricted_effect'] == pytest.approx(-.05)
    assert row['free_effect'] == pytest.approx(-.10)
    assert row['fee_effect'] == pytest.approx(-.0025)
