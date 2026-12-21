import pandas as pd
import pytest

from Stragety.MiniQMT_Stragety.DayT.DayT_v0647_BreakoutDayT import BreakoutInventory
from Stragety.MiniQMT_Stragety.DayT.DayT_v0648_TrailingCoreDayT import TrailingCore
from Stragety.MiniQMT_Stragety.DayT.DayT_v0649_StrongRecoveryDayT import StrongRecovery
from Stragety.MiniQMT_Stragety.DayT.DayT_v0650_CoreLotDayT import CoreLot
from Stragety.MiniQMT_Stragety.DayT.DayT_v0651_DynamicCoreDayT import DynamicCore


def bars(values):
    close = pd.Series(values, dtype=float)
    return pd.DataFrame(dict(close=close, high=close + 1, low=close - 1))


@pytest.mark.parametrize('factory', [BreakoutInventory, TrailingCore, StrongRecovery])
def test_entry_exit_and_order_bounds(factory):
    policy = factory()
    history = bars(range(50, 110))
    with pytest.raises(ValueError):
        policy.prepare(history.iloc[:-1])
    with pytest.raises(ValueError):
        policy.prepare(history.iloc[::-1])
    policy.prepare(history)
    assert policy.target == 200
    assert policy.decide(934, 110, 110, 0, 0, 30000) == 0
    assert policy.decide(935, 110, 110, 0, 0, 15000) == 100
    assert policy.decide(935, 110, 110, 0, 0, 11000) == 0
    assert policy.decide(1130, 110, 110, 0, 0, 30000) == 0
    policy.prepare(bars(list(range(50, 109)) + [85]))
    assert policy.target == 0
    assert policy.decide(935, 85, 85, 200, 100, 0) == -100
    assert policy.decide(936, 85, 85, 100, 0, 0) == 0


def test_entry_conditions_distinct_from_holding():
    mild = bars(range(200, 260))
    policy = StrongRecovery()
    policy.prepare(mild)
    assert policy.target == 0
    policy.prepare(bars(range(50, 110)))
    policy.prepare(mild)
    assert policy.target == 200
    breakout = BreakoutInventory()
    breakout.prepare(mild)
    assert breakout.target == 200


def test_t_sale_then_repurchase_only_after_fill():
    policy = StrongRecovery()
    policy.prepare(bars(range(50, 110)))
    assert policy.decide(940, 112, 106, 200, 200, 5000) == 0
    assert policy.decide(941, 109, 106, 200, 200, 100) == 0
    assert policy.decide(942, 109, 106, 200, 200, 5000) == -100
    assert policy.decide(943, 109, 106, 200, 200, 5000) == 0
    policy.sale = 109
    assert policy.decide(944, 108.5, 106, 100, 100, 15000) == 0
    assert policy.decide(945, 108, 106, 100, 100, 15000) == 100
    assert policy.decide(1445, 112, 106, 100, 100, 15000) == 100
    assert policy.decide(1456, 112, 106, 100, 100, 15000) == 0


def test_no_t_control_and_intraday_breakdown():
    for enabled in [False, True]:
        policy = TrailingCore(enabled)
        policy.prepare(bars(range(50, 110)))
        policy.decide(940, 112, 110, 200, 200, 5000)
        assert policy.decide(941, 109, 110, 200, 200, 5000) == (-100 if enabled else 0)


def test_core_policy_only_releases_last_lot_in_dynamic_variant():
    fixed = CoreLot()
    dynamic = DynamicCore()
    for policy in [fixed, dynamic]:
        policy.prepare(bars(range(50, 110)))
        assert policy.target == 200
        policy.prepare(bars(range(180, 120, -1)))
    assert fixed.decide(935, 120, 120, 200, 200, 0) == -100
    assert dynamic.decide(935, 120, 120, 200, 200, 0) == -200
    dynamic.prepare(bars(range(200, 260)))
    assert dynamic.target == 100
    assert dynamic.decide(935, 260, 260, 0, 0, 30000) == 100
