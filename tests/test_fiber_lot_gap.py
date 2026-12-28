import pytest

from Stragety.MiniQMT_Stragety.DayT.DayT_v0700_LotGap import LotGap, required_drop


def step(rule, day, held=0, quantity=400, cash=11600, entry=False, exit_now=False):
    rule.close(24, 30, not entry, not exit_now, 0)
    return rule.orders(day, [quantity], [held], [cash], 24.)[0]


def test_two_order_fee_buffer_and_lot_rounding():
    cap, drop = required_drop(11600, 24., 400)
    assert cap == 200
    assert drop == pytest.approx(1 - 22.58 / 24.07)
    assert required_drop(11600, 24., 300)[0] == 200


def test_existing_stock_and_large_gaps_do_not_wait():
    assert step(LotGap(), 1) == 400
    assert step(LotGap(), 1, held=100, entry=True) == 400
    assert step(LotGap(), 1, quantity=100, entry=True) == 100
    assert step(LotGap(), 1, cash=11050, entry=True) == 400
    assert step(LotGap(.05), 1, entry=True) == 400


def test_partial_fill_target_and_unfilled_retry():
    rule = LotGap()
    assert step(rule, 1, entry=True) == 200
    assert step(rule, 3) == 200
    rule.buy(24.)
    assert step(rule, 4, 100, 300) == 100
    rule.buy(24.)
    assert step(rule, 5, 200, 200) == 0
    assert step(rule, 6, 200, 300) == 300
    assert step(rule, 7, 200, 200) == 0
    assert step(rule, 8, 200, 300) == 300
    rule.buy(22.)
    assert step(rule, 9, 500, 0) == 0
    assert rule.events[0]['reason'] == 'filled'


def test_exit_and_expiry_override_cap():
    for exit_now in [False, True]:
        rule = LotGap()
        step(rule, 1, entry=True)
        step(rule, 4)
        rule.buy(24.)
        assert step(rule, 23, 200, 200) == 0
        if exit_now:
            assert step(rule, 23, 200, -200, exit_now=True) == -200
            assert rule.events[0]['reason'] == 'exit'
        else:
            assert step(rule, 24, 200, 200) == 200
            assert rule.events[0]['reason'] == 'timeout'


def test_reprice_before_fill_and_no_second_cap_in_same_cycle():
    rule = LotGap()
    assert step(rule, 1, entry=True) == 200
    assert step(rule, 2, cash=11050) == 400
    rule.buy(24.)
    assert step(rule, 3, held=100) == 400
    assert not rule.events


def test_target_hit_on_last_chance_keeps_original_exit():
    rule = LotGap(wait=40)
    step(rule, 1, entry=True)
    rule.buy(24.)
    assert step(rule, 40, 200, 300) == 300
    rule.buy(22.)
    assert step(rule, 41, 500, -500, exit_now=True) == -500
    assert rule.events[0]['reached']
