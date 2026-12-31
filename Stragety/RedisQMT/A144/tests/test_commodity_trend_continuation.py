# -*- coding: utf-8 -*-
"""Causal exit and independent strategy identity checks; no real bridge."""
import json
from types import SimpleNamespace

import pytest

from Stragety.RedisQMT.A144 import A144_v17_MonthMomentumTrendContinuation as policy
from Stragety.RedisQMT.A144.core.dual_regime_execution import Journal, RedisBroker, new_state


def position():
    return dict(quantity=1000, bought=1000, buy_notional=10000., buy_fee=5.,
                sell_notional=0., sell_fee=0.)


def signal(**changes):
    return dict(dict(is_reversion=False, good=True, leader=True, ma20=10., recovery_ma5=10.), **changes)


def bar(close):
    return {'close': close, 'low': close}


def test_fixed_profit_becomes_causal_peak_trailing_and_survives_restart():
    held = position()
    assert policy.secondary_exit(held, signal(), bar(10.7), '100000', 100) == ''
    assert policy.secondary_exit(held, signal(), bar(11.), '100100', 101) == ''
    held = json.loads(json.dumps(held))
    assert policy.secondary_exit(held, signal(), bar(10.8), '100200', 102) == ''
    assert policy.secondary_exit(held, signal(), bar(10.66), '100300', 103) == 'commodity-trailing-profit'


def test_unarmed_pullback_keeps_original_hard_stop():
    held = position()
    assert policy.secondary_exit(held, signal(), bar(10.5), '100000', 100) == ''
    assert policy.secondary_exit(held, signal(), bar(10.1), '100100', 101) == ''
    assert not held['commodity_trailing_armed']
    assert policy.secondary_exit(held, signal(), bar(9.59), '100200', 102) == 'stop'


def test_only_qualified_trend_can_extend_expiry_with_hard_upper_bound():
    assert policy.secondary_exit(position(), signal(), bar(10.5), '145000', 2400) == ''
    assert policy.secondary_exit(position(), signal(), bar(10.5), '144900', 4800) == ''
    assert policy.secondary_exit(position(), signal(), bar(10.5), '145000', 4800) == 'holding_expiry'
    for changed in ({'good': False}, {'leader': False}, {'ma20': 10.6}):
        assert policy.secondary_exit(position(), signal(**changed), bar(10.5), '145000', 2400) == 'holding_expiry'


def test_reversion_retains_original_profit_stop_and_expiry():
    reversion = signal(is_reversion=True, recovery_ma5=100.)
    assert policy.secondary_exit(position(), reversion, bar(10.21), '100000', 100) == 'profit'
    assert policy.secondary_exit(position(), reversion, bar(9.59), '100000', 100) == 'stop'
    assert policy.secondary_exit(position(), reversion, bar(10.01), '145000', 1200) == 'holding_expiry'


def test_new_state_and_broker_use_v17_namespace(tmp_path):
    state = new_state('test', 90000., policy.STRATEGY)
    assert state['strategy'] == 'A144V17'
    journal = Journal(tmp_path / 'state.json', state)
    unknown = SimpleNamespace(order_remark='A144V17-unknown')
    with pytest.raises(RuntimeError, match='absent from this checkpoint'):
        journal.reconcile(SimpleNamespace(orders=lambda: [unknown]), '20260804')
    requests = []

    def submit(account, rows, **kwargs):
        requests.extend(rows)
        return [{'accepted': True, 'order_sys_id': 'fake-id'}]

    broker = RedisBroker(SimpleNamespace(order_stock_batch=submit), object(), policy.STRATEGY)
    broker.submit(dict(code='159981.SZ', side='BUY', quantity=100, limit=2.,
                       remark='A144V17-example', key='A144V17-example'))
    assert requests[0]['strategy_name'] == 'A144V17'


def test_month_momentum_identifies_recovery_before_quarter_momentum():
    import pandas as pd
    from Stragety.RedisQMT.A144 import A144_v12_DualRegimePortfolio as baseline
    from Stragety.RedisQMT.A144 import A144_v17_MonthMomentumTrendContinuation as continuation
    # A recent recovery is still below its level sixty sessions ago.
    prices = [10.] * 200 + [10. - index*.05 for index in range(40)]
    prices += [8.05 + index*.05 for index in range(20)]
    frames = {code: pd.DataFrame({'close': prices, 'amount': 1e8}) for code in continuation.CODES}
    original = baseline.secondary_signals(frames, True)
    combined = continuation.secondary_signals(frames, True)
    assert not any(original[code]['leader'] for code in baseline.COMMODITY_CODES)
    assert combined[continuation.COMMODITY_CODES[0]]['leader']
