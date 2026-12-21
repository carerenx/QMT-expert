import numpy as np
import pytest

from Stragety.MiniQMT_Stragety.DayT.DayT_v0652_FiberCycle import FiberCycle
from Stragety.MiniQMT_Stragety.DayT.DayT_v0653_FiberDualCycle import overlay
from Stragety.MiniQMT_Stragety.core.fiber_cycle import transition, quantity


def armed():
    model = FiberCycle()
    for i in range(79):
        model.close_session(f'{i:03}', 100.)
    model.close_session('079', 181.)
    return model


def test_peak_not_forgotten_and_reentry_requires_confirmation():
    model = armed()
    model.close_session('080', 200.)
    model.close_session('081', 166.)
    assert model.invested
    model.close_session('082', 164.)
    assert not model.invested
    model.close_session('083', 100.)
    assert not model.invested
    for i in range(84, 90):
        model.close_session(f'{i:03}', 99.)
    model.close_session('090', 104.)
    assert model.invested and model.peak == 0


def test_breakout_reentry_and_no_same_day_decision():
    model = armed()
    model.close_session('080', 130.)
    assert model.plan('080', 935, 130., 200, 200, 0.) == (0,None)
    assert model.plan('081', 935, 130., 200, 100, 0.) == (-100,129.61)
    assert model.plan('081', 935, 130., 200, 100, 0.) == (0,None)
    model.close_session('081', 185.)
    assert model.invested and model.peak == 0
    assert model.plan('082', 936, 185., 0, 0, 40000) == (0,None)
    assert model.plan('082', 935, 185., 0, 0, 40000)[0] == 200


def test_ex_dividend_is_not_a_price_stop():
    model = armed()
    model.close_session('080', 145., dividend=36.)
    assert model.invested and model.closes[-1] == pytest.approx(181.)
    with pytest.raises(ValueError):
        model.close_session('080', 145.)
    with pytest.raises(ValueError):
        model.close_session('081', np.nan)
    with pytest.raises(ValueError):
        model.plan('081',935,0.,200,200,10.)


def test_full_lot_reserve_and_sellable():
    model = armed()
    assert model.plan('080',935,10.,0,0,1008.)[0] == 0
    assert model.plan('081',935,10.,0,0,1009.)[0] == 100
    assert model.plan('082',935,10.,0,0,10000.)[0] == 900
    assert quantity(False, 500, 0., 10., 100, True) == -400
    assert quantity(True, 200, 30000., 10., 0, False) == 0


def test_fast_and_slow_do_not_both_order():
    invested = np.array([True, True])
    peak = np.array([200., 200.])
    slow = np.array([0., 200.])
    state, updated = overlay(invested, peak, slow, 175., 140., 180., .4, .05, .45)
    assert state.tolist() == [False, True]
    assert updated.tolist() == [200., 0.]


def test_array_state_matches_scalar_across_cycles():
    rng = np.random.default_rng(42)
    prices = 100 * np.exp(np.cumsum(rng.normal(0, .08, 500)))
    model = FiberCycle()
    invested = np.array([True])
    peak = np.zeros(1)
    for i, price in enumerate(prices):
        model.close_session(f'{i:03}', price)
        if i >= 79:
            invested, peak = transition(invested, peak, price, min(prices[i-79:i+1]),
                                        np.mean(prices[i-5:i+1]), .8, .175, .475)
        assert model.invested == invested[0]
        assert model.peak == pytest.approx(peak[0])
