import pytest

from Stragety.MiniQMT_Stragety.DayT.DayT_v0697_ReentryLoss import ReentryLoss


def order(rule, close, shares, was=True, target=True, peak=0, day=1):
    rule.close(close, 0, was, target, peak)
    return rule.orders(day, [100 if target else -shares], [shares], None, None)[0]


def test_only_real_first_recovery_fill_sets_basis():
    rule = ReentryLoss()
    assert order(rule, 100, 200) == 100
    rule.buy(100)
    assert order(rule, 80, 300) == 100
    assert order(rule, 80, 0, was=False) == 100
    assert order(rule, 60, 0) == 100
    rule.buy(100)
    rule.buy(75)
    assert order(rule, 90.01, 700) == 100
    assert order(rule, 90, 700) == -400
    assert order(rule, 89, 500) == -200
    assert order(rule, 95, 300) == 0
    assert order(rule, 100, 300) == 100
    assert order(rule, 80, 400) == 100
    assert len(rule.triggers) == 1


@pytest.mark.parametrize('flat,cut', [(True, -400), (False, -200)])
def test_original_exit_and_arming_override_cap(flat, cut):
    rule = ReentryLoss(liquidate=flat)
    order(rule, 100, 0, was=False)
    rule.buy(100)
    assert order(rule, 85, 400) == cut
    assert order(rule, 86, 200, peak=90) == 100
    assert order(rule, 70, 200, target=False, peak=90) == -200
    assert rule.cost is None and not rule.used
    order(rule, 75, 100, was=False)
    rule.buy(75)
    assert order(rule, 55, 200) == 100
