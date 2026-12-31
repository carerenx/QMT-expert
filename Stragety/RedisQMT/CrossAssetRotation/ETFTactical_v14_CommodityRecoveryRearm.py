# -*- coding: utf-8 -*-
"""Offline: python -m Stragety.RedisQMT.CrossAssetRotation.research.tactical_year --recovery-rearm --capital 90000

Keep the original three-commodity trend rules and the 10% portfolio brake.
Allow one early rearm per calendar year after 20 completed flat sessions, if
at least two commodity ETFs are above MA20 and the eligible leader closes
above the previous 20 completed closes. Preserve cash and rebase the brake.
See CommodityRecoveryRearm_v14_20261125.md for the comparison.
"""

STRATEGY = 'ETFTACTICALV14'
FLAT_SESSIONS = 20


def prepare_rearm(state, day, daily, signals):
    year = day[:4]
    calendar_reset = state.get('risk_year') != year
    if calendar_reset or not state.get('risk_stopped') or state['positions']:
        state['recovery_flat_sessions'] = 0
        return False
    if state.get('last_rearm_year') == year:
        return False
    flat_sessions = state.get('recovery_flat_sessions', 0)
    state['recovery_flat_sessions'] = flat_sessions + 1
    if flat_sessions < FLAT_SESSIONS:
        return False
    breadth = sum(bool(daily[code].close.iloc[-1] > signals[code]['ma20']) for code in signals)
    if breadth < 2:
        return False
    leader = next((code for code, signal in signals.items() if signal['leader']), None)
    if leader is None:
        return False
    close = daily[leader].close
    if len(close) < 21 or close.iloc[-1] <= close.iloc[-21:-1].max():
        return False
    state.setdefault('recovery_events', []).append(dict(
        date=day, leader=leader, flat_sessions=flat_sessions, breadth=breadth,
        signal_asof=str(close.index[-1]), prior_stop=state.get('risk_stop_signal'), cash=state['cash']))
    state['last_rearm_year'] = year
    state['risk_peak'] = state['cash']
    state['risk_stopped'] = False
    state['recovery_flat_sessions'] = 0
    state.pop('risk_stop_signal', None)
    return True
