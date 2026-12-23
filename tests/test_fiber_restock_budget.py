from Stragety.MiniQMT_Stragety.DayT.DayT_v0695_RestockBudget import RestockBudget, affordable_sale


def test_sale_size_changes_with_rebound_and_fees():
    assert affordable_sale(300, 0, 120, 10, 10, .05) == 100
    assert affordable_sale(300, 0, 120, 10, 10, .10) == 100
    assert affordable_sale(300, 0, 120, 10, 10, .15) == 0
    assert affordable_sale(300, 0, 110, 10, 10, .10) == 0
    assert affordable_sale(300, 0, 230, 10, 10, .10) == 200


def test_partial_fill_does_not_double_spend_cash():
    rule = RestockBudget(.10)
    assert rule.apply(True, -300, 500, 230, 10) == -200
    assert rule.apply(True, -200, 400, 1221, 10) == -100
    assert rule.apply(True, -100, 300, 2212, 10) == 0
    assert rule.apply(False, -300, 300, 0, 10) == -300


def test_lower_quote_cannot_relax_anchor_until_released():
    rule = RestockBudget(.10)
    assert rule.apply(True, -100, 300, 0, 10) == 0
    assert rule.apply(True, -100, 300, 200, 8) == 0
    assert rule.apply(False, 100, 200, 0, 8) == 100
    assert rule.apply(True, -100, 300, 200, 8) == -100


def test_pause_only_blocks_protective_sales():
    rule = RestockBudget(0)
    assert rule.apply(True, -200, 400, 5000, 10) == 0
    assert rule.apply(True, 100, 200, 5000, 10) == 100
    assert rule.apply(False, -300, 300, 5000, 10) == -300
