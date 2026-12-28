import pytest

from backtest.fiber_partial_breakout import LotGap, PartialBreakout


def enter(mode='one'):
    rule = PartialBreakout(LotGap(), mode)
    rule.close(24, 48, False, True, 0)
    assert rule.orders(0, [800], [0], [21300], 24.) == [400]
    rule.buy(24.)
    return rule


def order(rule, day, price=25.2, held=400, size=400):
    rule.close(price, 0, True, True, 0)
    return rule.orders(day, [size], [held], [11000], price)[0]


@pytest.mark.parametrize('mode,qty', [('one',100), ('half',200), ('all_once',300), ('reserve',100)])
def test_partial_once_even_if_not_filled(mode, qty):
    rule = enter(mode)
    assert order(rule, 1, 25.19, size=300) == 0
    assert order(rule, 2, size=300) == qty
    assert order(rule, 3, size=300) == 0
    assert order(rule, 4, size=500) == 500


def test_reserve_requires_two_lots_and_does_not_extend_deadline():
    rule = enter('reserve')
    assert order(rule, 1, size=100) == 0
    assert order(rule, 2, size=200) == 100
    rule.buy(25.2)
    assert order(rule, 19, held=500, size=300) == 0
    assert order(rule, 20, held=500, size=300) == 300


def test_normal_fill_allowance_and_exit_priority():
    rule = enter()
    assert order(rule, 1, held=200, size=500) == 300
    rule.buy(25.2)
    assert order(rule, 2, held=500, size=300) == 0
    rule.close(20., 28., True, False, 28.)
    assert rule.orders(3, [-500], [500], [100], 20.) == [-500]
    assert rule.gap.active is None


def test_target_affordable_does_not_consume_breakout():
    rule = enter()
    assert order(rule, 1, size=500) == 500
    assert 'attempt' not in rule.gap.active
    assert order(rule, 2, size=300) == 100
