# -*- coding: utf-8 -*-
"""Offline: python -m Stragety.RedisQMT.CrossAssetRotation.research.tactical_year --protected-handoff --capital 90000

After the primary commodity campaign has braked and liquidated, reserve 75%
of actual cash and hand the remaining cash to a single-position faster
commodity sleeve. Use completed index weakness, 20-day commodity leadership
and the original morning minute confirmation. Use a hard stop, profit trail
and 10/20-session age logic. See ProtectedMomentumHandoff_v15_20261125.md.
"""

STRATEGY = 'ETFTACTICALV15'
CODES = ('159980.SZ', '159981.SZ', '159985.SZ')
MAX_PRIMARY_POSITIONS = 0
MAX_PRIMARY_ENTRIES = 0
PRIMARY_BREADTH_LOOKBACK = 5
MAX_SECONDARY_ENTRIES = 2
SECONDARY_WEIGHT = 1.
REVERSION_RECOVERY_MA_DAYS = 5
RESERVED_CASH_FRACTION = .75


def secondary_signals(daily, index_down):
    result = {}
    for code in CODES:
        frame = daily[code]
        average = frame.close.tail(20).mean()
        momentum = frame.close.iloc[-1] / frame.close.iloc[-21] - 1
        good = frame.close.iloc[-1] > average and momentum > 0 and frame.amount.tail(20).mean() >= 3e7
        result[code] = dict(ma20=float(average), score=float(momentum), good=bool(good),
                            index_down=bool(index_down), is_reversion=False)
    valid = [code for code in CODES if result[code]['good']]
    leader = max(valid, key=lambda code: result[code]['score']) if valid else None
    for code in CODES:
        result[code]['leader'] = code == leader
    return result


def secondary_entry(signal, bar, midpoint, time, enabled):
    return (enabled and '093100' <= time <= '094000' and bar.get('tradable', True)
            and signal['leader'] and signal['index_down']
            and bar['close'] >= signal['ma20'] and bar['close'] >= midpoint)


def secondary_exit(position, signal, bar, time, age):
    if not bar.get('tradable', True):
        return ''
    entry = position['buy_notional'] / position['bought']
    close = float(bar['close'])
    if close <= entry * .96:
        return 'stop'
    peak = max(float(position.get('commodity_close_peak', entry)), close)
    position['commodity_close_peak'] = peak
    armed = position.get('commodity_trailing_armed', False) or close >= entry * 1.06
    position['commodity_trailing_armed'] = armed
    if armed and close <= peak * .97:
        return 'commodity-trailing-profit'
    if age >= 10 * 240 and time >= '145000':
        continuing = signal['good'] and signal['leader'] and close >= signal['ma20']
        if age >= 20 * 240 or not continuing:
            return 'holding_expiry'
    return ''


def handoff_cash(state, day):
    if state.get('momentum_handoff') is None and state.get('risk_stopped') and not state['positions']:
        cash = state['cash']
        state['momentum_handoff'] = dict(day=day, from_stop=state['risk_stop_signal'],
                                         starting_cash=cash, reserve=cash * RESERVED_CASH_FRACTION)
    return state.get('momentum_handoff')
