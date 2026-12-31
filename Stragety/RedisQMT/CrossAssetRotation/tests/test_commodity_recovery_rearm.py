import pandas as pd

from Stragety.RedisQMT.CrossAssetRotation.ETFTactical_v14_CommodityRecoveryRearm import (
    prepare_rearm,
)


def market():
    frame = pd.DataFrame({'close': [10.0] * 20 + [11.0]}, index=[str(20260101 + i) for i in range(21)])
    daily = {'first': frame, 'second': frame}
    signals = {'first': {'ma20': 10, 'leader': True}, 'second': {'ma20': 10, 'leader': False}}
    return daily, signals


def test_rearm_requires_twenty_already_completed_flat_sessions():
    state = dict(risk_year='2026', risk_stopped=True, positions={}, cash=95000,
                 recovery_flat_sessions=19, risk_stop_signal='20260101135200', risk_peak=110000)
    daily, signals = market()
    assert not prepare_rearm(state, '20260202', daily, signals)
    assert prepare_rearm(state, '20260203', daily, signals)
    assert state['risk_peak'] == state['cash'] == 95000
    assert state['recovery_events'][0]['flat_sessions'] == 20
    state.update(risk_stopped=True, recovery_flat_sessions=25)
    assert not prepare_rearm(state, '20260301', daily, signals)


def test_no_rearm_with_unsold_positions_or_without_new_high():
    state = dict(risk_year='2026', risk_stopped=True, positions={'first': {'quantity': 100}},
                 cash=80000, recovery_flat_sessions=22)
    daily, signals = market()
    assert not prepare_rearm(state, '20260202', daily, signals)
    assert state['recovery_flat_sessions'] == 0
    state.update(positions={}, recovery_flat_sessions=22)
    daily['first'].loc[daily['first'].index[-2], 'close'] = 11
    assert not prepare_rearm(state, '20260203', daily, signals)
