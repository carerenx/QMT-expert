from backtest.fiber_expiry_price import ExpiryPrice, LotGap


def start(duration=20):
    rule = ExpiryPrice(LotGap(), [24.] * 60, duration=duration)
    rule.close(24., 48., False, True, 0.)
    assert rule.orders(0, [400], [0], [11600], 24.) == [200]
    rule.buy(24.)
    return rule


def order(rule, i, quote, held=200, qty=200, last=24.):
    rule.close(last, 0., True, True, 0.)
    return rule.orders(i, [qty], [held], [6000], quote)[0]


def test_expiry_only_and_limit_not_quote():
    rule = start()
    assert order(rule, 19, 24.) == 0
    assert order(rule, 20, 25.20) == 0
    assert order(rule, 21, 25.12) == 200
    assert len(rule.blocked) == 1
    assert order(rule, 39, 27.) == 0
    assert order(rule, 40, 27.) == 200


def test_adjusted_cost_and_partial_fill_do_not_change_anchor():
    rule = start()
    rule.previous[20] = 22.
    assert order(rule, 20, 24.) == 0
    assert order(rule, 21, 24.) == 200
    rule.buy(25.)
    assert order(rule, 22, 25.5, held=300, qty=100) == 0
    assert order(rule, 23, 25.5, held=500, qty=100) == 100


def test_cycle_exit_cancels_persistent_price_guard():
    rule = start(None)
    assert order(rule, 20, 27.) == 0
    assert order(rule, 50, 27.) == 0
    rule.close(20., 40., True, False, 40.)
    assert rule.orders(51, [-200], [200], [6000], 27.) == [-200]
    assert rule.expiry is None


def test_target_and_original_timeout_take_precedence():
    rule = start()
    assert order(rule, 20, 27., held=500, qty=100) == 100
    assert rule.expiry is None
    assert order(start(0), 20, 27.) == 200
