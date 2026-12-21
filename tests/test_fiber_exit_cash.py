from Stragety.MiniQMT_Stragety.DayT.DayT_v0687_ExitCash import ExitCash


def order(policy, shares, quantity):
    return policy.orders(0, [quantity], [shares], None, None)[0]


def test_partial_exit_does_not_unlock():
    policy = ExitCash({'deep'})
    assert order(policy, 200, 100) == 0
    assert order(policy, 200, -200) == -200
    policy.close(50, 100, False, True, 0)
    assert order(policy, 100, 400) == 100
    policy.close(60, 0, True, True, 0)
    assert order(policy, 0, 400) == 200


def test_restore_reason_persists_across_partial_buys():
    policy = ExitCash({'deep'})
    policy.close(50, 100, False, True, 0)
    assert order(policy, 0, 400) == 400
    policy.close(60, 0, True, True, 0)
    assert order(policy, 200, 200) == 200
    policy.close(101, 100, False, True, 0)
    assert order(policy, 0, 400) == 200


def test_initial_budget_survives_missed_fill_until_restoration():
    policy = ExitCash({'locked', 'breakout'})
    assert order(policy, 200, 200) == 200
    assert order(policy, 200, 500) == 200
    assert order(policy, 300, 400) == 100
    assert order(policy, 400, 300) == 0
    policy.close(101, 100, False, True, 0)
    assert order(policy, 0, 600) == 600
