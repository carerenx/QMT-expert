from Stragety.MiniQMT_Stragety.DayT.DayT_v0699_SecondBuy import SecondBuy


def plan(rule, day, price, held=0, qty=700, entry=False, exit_now=False, peak=200):
    rule.close(price, peak, not entry, not exit_now, 0)
    return rule.orders(day, [qty], [held], [0], price)[0]


def test_only_flat_recovery_and_actual_fill_start_clock():
    rule = SecondBuy()
    assert plan(rule, 0, 100) == 700
    assert plan(rule, 1, 100, held=100, entry=True) == 700
    assert plan(rule, 2, 100, entry=True) == 400
    assert plan(rule, 3, 99, qty=600) == 300
    rule.buy(100)
    assert plan(rule, 4, 101, held=100) == 200
    rule.buy(101)
    assert plan(rule, 22, 102, held=300) == 0
    assert plan(rule, 23, 102, held=300) == 700
    assert rule.events[-1]['reason'] == 'timeout'


def test_dip_requires_bounce_from_lowest_completed_close():
    rule = SecondBuy()
    plan(rule, 1, 99, entry=True)
    rule.buy(100)
    for day, price in enumerate([91, 94, 90, 80, 82.39], start=2):
        assert plan(rule, day, price, held=400) == 0
    assert plan(rule, 7, 82.4, held=400) == 700
    assert rule.events[-1]['reason'] == 'dip'


def test_exit_preempts_second_buy_and_breakout_can_be_exempt():
    rule = SecondBuy(kind='deep')
    assert plan(rule, 1, 201, entry=True) == 700
    assert plan(rule, 2, 98, entry=True) == 400
    rule.buy(100)
    assert plan(rule, 3, 70, held=400, qty=-400, exit_now=True) == -400
    assert rule.active is None


def test_unfilled_single_lot_retries_and_upward_confirmation():
    rule = SecondBuy()
    assert plan(rule, 1, 97, qty=100, entry=True) == 100
    assert plan(rule, 2, 97, qty=200) == 100
    rule.buy(100)
    assert plan(rule, 3, 104.99, held=100) == 0
    assert plan(rule, 4, 105, held=100) == 700
    assert rule.events[-1]['reason'] == 'up'
    assert plan(rule, 5, 98, qty=100, entry=True) == 100
    rule.buy(99)
    assert rule.active is None
