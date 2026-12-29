import numpy as np

from Stragety.MiniQMT_Stragety.DayT.DayT_v0712_ConfirmExit import ConfirmExit
from Stragety.MiniQMT_Stragety.core.fiber_cycle import transition


def step(rule, price, full=True):
    invested, peak = transition(np.bool_(full), 100., price, 50., 50., .8, .175, .475)
    return rule.close(price, 100., full, invested, peak)


def test_boundary_and_exit_priority():
    rule = ConfirmExit()
    assert step(rule, 82.5) == (True, 100.)
    assert rule.orders(0, [200], [300], [20000], 82) == [0]
    assert step(rule, 82.5) == (False, 100.)
    assert rule.orders(1, [-300], [300], [20000], 82) == [-300]
    assert step(rule, 82., False) == (False, 100.)
    assert step(rule, 51., False) == (True, 0.)


def test_recovery_cancels_wait_and_new_breach_restarts():
    rule = ConfirmExit()
    assert step(rule, 81.) == (True, 100.)
    assert step(rule, 82.51) == (True, 100.)
    assert rule.orders(1, [100], [300], [20000], 82) == [100]
    assert step(rule, 82.) == (True, 100.)
    assert step(rule, 101.) == (True, 101.)
    assert not rule.waiting
