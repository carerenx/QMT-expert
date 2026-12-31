from Stragety.RedisQMT.CrossAssetRotation.ETFTactical_v15_ProtectedMomentumHandoff import (
    handoff_cash, secondary_entry, secondary_exit,
)


def test_reserve_is_set_once_after_full_liquidation_and_never_rebased():
    state = dict(cash=130000, risk_stopped=True, risk_stop_signal='20260401135200',
                 positions={'159981.SZ': {'quantity': 100}})
    assert handoff_cash(state, '20260402') is None
    state['positions'].clear()
    handoff = handoff_cash(state, '20260403')
    assert handoff['reserve'] == 97500
    state['cash'] = 140000
    assert handoff_cash(state, '20260601') == handoff


def test_morning_confirm_uses_market_weakness_and_profit_trail_is_armed_by_price():
    signal = dict(leader=True, index_down=False, ma20=9, good=True)
    assert not secondary_entry(signal, dict(close=10), 9, '093300', True)
    assert secondary_entry(dict(signal, index_down=True), dict(close=10), 9, '093300', True)
    position = dict(buy_notional=1000, bought=100)
    assert secondary_exit(position, signal, dict(close=10.8), '100000', 100) == ''
    assert secondary_exit(position, signal, dict(close=10.45), '100100', 101) == 'commodity-trailing-profit'
