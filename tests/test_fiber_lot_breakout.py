from backtest.fiber_lot_breakout import LotBreakout, LotGap


def enter(**options):
    policy = LotBreakout(LotGap(), [24., 24., 20., 24., 24.], **options)
    policy.close(24., 48., False, True, 0.)
    assert policy.orders(0, [400], [0], [11600], 24.) == [200]
    policy.buy(24.)
    return policy


def step(policy, i, close, quote=24., qty=200, held=200):
    policy.close(close, 0., True, True, 0.)
    return policy.orders(i, [qty], [held], [6000], quote)[0]


def test_breakout_uses_first_fill_and_releases_even_without_fill():
    p = enter()
    assert step(p, 1, 25.19, held=100) == 100
    p.buy(25.)
    assert step(p, 2, 25.20) == 200
    assert p.gap.events[-1]['release'] == 2
    assert step(p, 3, 23.) == 200


def test_consecutive_closes_reset():
    p = enter(confirm=2)
    assert step(p, 1, 26.) == 0
    assert step(p, 2, 24.) == 0
    assert step(p, 3, 26.) == 0
    assert step(p, 4, 26.) == 200


def test_intraday_quote_adjusted_for_reference_price():
    p = enter(use_quote=True)
    assert step(p, 1, 27., quote=22.) == 0
    assert step(p, 2, 24., quote=21.1) == 200


def test_cycle_exit_and_target_take_precedence():
    p = enter()
    p.close(26., 40., True, False, 40.)
    assert p.orders(1, [-200], [200], [6000], 27.) == [-200]
    assert p.gap.events[-1]['reason'] == 'exit'
    p = enter()
    assert step(p, 1, 26., qty=0, held=500) == 0
    assert p.gap.events[-1]['reason'] == 'filled'
