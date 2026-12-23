import numpy as np

from backtest.fiber_cycle_t import Overlay, reversal, session


def bars():
    return dict(mark=np.full((1,240), 103.), open=np.full((1,240), 103.),
                previous=[100.], volume=np.full((1,240), 300),
                close=np.full((1,240), 103.), days=['20260105'])


def test_confirmation_waits_two_minutes_and_uses_only_completed_prices():
    signal = dict(do_short=True, sell_trigger=102., trend='bear', atr_pct=.05)
    prices = np.full(240, 100.)
    prices[9:12] = [103, 102.5, 102.6]
    hit = reversal(prices, signal)
    assert hit[0] == 11
    prices[12:] = 120
    assert reversal(prices, signal) == hit
    assert reversal(prices, dict(signal, do_short=False)) is None


def test_core_and_tracking_gate():
    b = bars()
    policy = Overlay('protected', None, {0:(11,.01)})
    policy.close(100, 0, True, True, 100)
    assert not policy.session(b, 0, 2000, 0, 300)
    policy.close(100, 0, True, True, 0)
    assert not policy.session(b, 0, 2000, 0, 200)
    assert len(policy.session(b, 0, 2000, 0, 300)) == 2


def test_buyback_waits_for_bounce_and_obeys_capacity():
    b = bars()
    b['mark'][0,12:15] = [101, 100, 100.2]
    b['open'][0,15] = 100.2
    fills = session(b, 0, 2000, 1, (11,.01))
    assert [x[:3] for x in fills] == [(12,-100,102.99),(15,100,100.21)]
    b['volume'][0,13:] = 99
    assert len(session(b, 0, 2000, 1, (11,.01))) == 1
    b['volume'][0,12] = 99
    assert not session(b, 0, 2000, 1, (11,.01))


def test_insufficient_buyback_cash_blocks_sale():
    assert not session(bars(), 0, 0, 0, (11,.01))


def test_alternative_buybacks_keep_sell_fill_and_wait_until_next_open():
    b = bars()
    b['mark'][0,20] = 100
    b['open'][0,21] = 100
    exits = {'symmetric':21, 'minutes':42, 'late':230}
    for rule, minute in exits.items():
        fills = session(b, 0, 2000, 0, (11,.01), rule)
        assert fills[0][:3] == (12, -100, 103)
        assert fills[1][0] == minute
