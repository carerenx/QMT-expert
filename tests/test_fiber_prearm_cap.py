import numpy as np
import pandas as pd

from Stragety.MiniQMT_Stragety.DayT.DayT_v0719_PreArmCap import PreArmCap


def test_weak_ma60_caps_only_buying():
    history = pd.Series([100.] * 59 + [90.] * 61)
    policy = PreArmCap(history)
    policy.close(90., 0., True, True, 0.)
    assert policy.orders(0, [300], [200], [0.], 90.) == [0]
    assert policy.orders(0, [-400], [400], [0.], 90.) == [-400]
    assert policy.orders(0, [200], [200], [0.], 90.) == [0]


def test_strong_ma60_leaves_plan_untouched():
    history = pd.Series([100.] * 120)
    policy = PreArmCap(history)
    policy.close(100., 0., True, True, 0.)
    assert policy.orders(0, [300], [0], [0.], 100.) == [300]


def test_cap_is_permanent_after_arming():
    history = pd.Series([100.] * 59 + [90.] * 61)
    policy = PreArmCap(history)
    policy.close(90., 0., True, True, 0.)
    assert policy.armed is False and policy.limit == 200
    policy.close(90., 0., True, True, 100.)
    assert policy.armed is True
    # Armed: the cap is released even though the cycle re-arms with a new peak later.
    policy.close(90., 100., True, True, 0.)
    policy.close(90., 0., True, True, 150.)
    assert policy.orders(3, [300], [200], [0.], 90.) == [300]


def test_cap_never_sells_below_current_holdings():
    history = pd.Series([100.] * 59 + [90.] * 61)
    policy = PreArmCap(history)
    policy.close(90., 0., True, True, 0.)
    assert policy.orders(0, [200], [400], [0.], 90.) == [0]
    assert policy.orders(0, [100], [400], [0.], 90.) == [0]


def test_cap_uses_strictly_past_mean():
    history = pd.Series([100.] * 59 + [90.] * 61)
    policy = PreArmCap(history)
    policy.close(90., 0., True, True, 0.)
    assert policy.limit == 200
    assert policy.orders(0, [500], [300], [0.], 90.) == [0]
