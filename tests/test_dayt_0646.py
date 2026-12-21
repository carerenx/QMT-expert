import pandas as pd

from Stragety.MiniQMT_Stragety.DayT.DayT_v0646_TrendInventoryDayT import TrendInventory


def prepared():
    policy = TrendInventory()
    policy.prepare(pd.DataFrame({'close': [100.] * 60, 'high': 102., 'low': 98.}))
    return policy


def test_exit_and_reentry_from_zero():
    policy = prepared()
    prices = [100.] * 59 + [80.]
    history = pd.DataFrame({'close': prices, 'high': prices, 'low': prices})
    policy.prepare(history)
    assert policy.decide(935, 80, 80, 200, 100, 0) == -100
    assert policy.decide(936, 80, 80, 100, 0, 0) == 0
    policy.prepare(history.assign(close=100., high=102., low=98.))
    assert policy.decide(935, 100, 100, 0, 0, 15000) == 100
    assert policy.decide(935, 100, 100, 0, 0, 10000) == 0


def test_peak_then_pullback_and_repurchase():
    policy = prepared()
    assert policy.decide(940, 104, 100, 200, 200, 1000) == 0
    assert policy.decide(941, 103, 100, 200, 200, 100) == 0
    assert policy.decide(942, 103, 100, 200, 200, 1000) == -100
    policy.sale = 103.
    assert policy.decide(943, 102, 100, 100, 100, 11000) == 0
    assert policy.decide(944, 101, 100, 100, 100, 11000) == 100
    assert policy.decide(945, 103, 100, 200, 100, 1000) == 0
    assert policy.decide(1445, 104, 100, 100, 100, 11000) == 100
    assert policy.decide(1456, 104, 100, 100, 100, 11000) == 0


def test_no_sale_without_fee_space_or_settlement():
    policy = prepared()
    policy.atr = .1
    policy.peak = 105.
    assert policy.decide(940, 103, 100, 200, 200, 5000) == 0
    policy.atr = 4.
    assert policy.decide(940, 103, 100, 200, 0, 5000) == 0
