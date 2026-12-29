from backtest.fiber_restore_lots import Audit
from Stragety.MiniQMT_Stragety.DayT.DayT_v0713_RestoreLots import RestoreLots


def sell(rule):
    rule.close(82, 100, True, False, 100)
    assert rule.orders(0, [-400], [400], [0], 82) == [-400]
    rule.close(81, 100, False, False, 100)
    assert rule.orders(1, [-200], [200], [0], 81) == [-200]
    rule.close(101, 100, False, True, 0)


def test_wait_until_affordable_then_allow_partial_fill():
    rule = RestoreLots()
    sell(rule)
    assert rule.orders(2, [300], [0], [35000], 101) == [0]
    assert rule.orders(3, [400], [0], [35000], 85) == [400]
    rule.buy(85)
    assert rule.orders(4, [100], [100], [26500], 140) == [100]


def test_expired_cycle_does_not_block_next_entry():
    rule = RestoreLots()
    sell(rule)
    assert rule.orders(2, [300], [0], [35000], 101) == [0]
    rule.close(82, 100, True, False, 100)
    rule.orders(3, [0], [0], [35000], 82)
    rule.close(101, 100, False, True, 0)
    assert rule.orders(4, [300], [0], [35000], 101) == [300]


def test_initial_capacity_then_price_rises_before_fill():
    rule = Audit(True)
    sell(rule)
    assert rule.orders(2, [400], [0], [41000], 101) == [400]
    assert rule.orders(3, [300], [0], [41000], 104) == [0]
    assert rule.first_gap == 3
    assert rule.events[0]['gap'] == 0


def test_incomplete_sale_never_blocks_reinvestment():
    rule = RestoreLots()
    sell(rule)
    assert rule.orders(2, [100], [200], [15000], 101) == [100]
