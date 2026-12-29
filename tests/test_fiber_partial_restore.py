from Stragety.MiniQMT_Stragety.DayT.DayT_v0714_PartialRestore import PartialRestore


def order(rule, held, qty):
    return rule.orders(0, [qty], [held], [0], 100)[0]


def cycle():
    rule = PartialRestore()
    rule.close(82, 100, True, False, 100)
    assert order(rule, 400, -400) == -400
    assert order(rule, 200, -200) == -200
    rule.close(101, 100, False, True, 0)
    return rule


def test_odd_lots_partial_fill_and_release():
    rule = cycle()
    assert order(rule, 0, 300) == 200
    rule.buy(100)
    assert order(rule, 100, 200) == 100
    rule.buy(100)
    assert order(rule, 200, 100) == 0
    assert order(rule, 200, 200) == 200
    assert rule.cap is None
    assert order(rule, 200, 100) == 100


def test_no_budget_and_single_lot():
    rule = cycle()
    assert order(rule, 0, 0) == 0
    assert rule.cap is None
    assert order(rule, 0, 100) == 100
    rule.buy(100)
    assert order(rule, 100, 100) == 0
    rule.close(82, 100, True, False, 100)
    assert order(rule, 100, -100) == -100
    rule.close(101, 100, False, True, 0)
    assert order(rule, 0, 100) == 100
    assert rule.cap is None


def test_initial_full_budget_without_fill_then_gap():
    rule = cycle()
    assert order(rule, 0, 400) == 400
    assert order(rule, 0, 200) == 100


def test_incomplete_sale_and_normal_fill_are_unrestricted():
    rule = cycle()
    assert order(rule, 100, 200) == 200
    rule = cycle()
    assert order(rule, 0, 500) == 500
    rule.buy(100)
    assert order(rule, 100, 200) == 200
