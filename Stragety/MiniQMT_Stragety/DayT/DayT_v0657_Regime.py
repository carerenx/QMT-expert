# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_regime.py -q
# 离线研究 python -m backtest.fiber_regime develop 和 python -m backtest.fiber_regime validate
# 无实盘入口，详见 DayT_v0657_Regime.md。80日低点涨80%后跟踪峰值，回撤17.5%清仓。
# 深跌47.5%站回MA6或突破原峰恢复。持仓期个股低于MA60且MA20五日下行、上证低于MA60，
# 分别或同时触发半仓，离开弱势并站回MA20后恢复。下一交易日09:35整手限价±0.3%。

RULES = ('stock', 'market', 'both')


def targets(history, index, rule):
    """Return next-session targets. Signed half positions preserve the direction of entry."""
    if rule not in RULES or not history.index.equals(index.index) or index.isna().any():
        raise ValueError('invalid rule or misaligned market history')
    ma = history.rolling(20).mean()
    weak = (history < history.rolling(60).mean()) & (ma < ma.shift(5))
    market = index < index.rolling(60).mean()
    recover = history >= ma
    rebound = index >= index.rolling(20).mean()
    if rule == 'market':
        weak = market
        recover = rebound
    elif rule == 'both':
        weak = weak & market
        recover = recover & rebound
    peak = 0.
    full = True
    reduced = False
    state = 2
    for price, low, fast, risk, ready in zip(history, history.rolling(80).min(),
                                             history.rolling(6).mean(), weak, recover):
        if full:
            if peak or price >= low * 1.8:
                peak = max(peak, price)
                if price <= peak * .825:
                    full = False
        elif price > peak or (price <= peak * .525 and price >= fast):
            full = True
            peak = 0.
        if risk:
            reduced = True
        elif ready:
            reduced = False
        if not full:
            state = 0
        elif not reduced:
            state = 2
        elif state == 2:
            state = -1
        elif state == 0:
            state = 1
        yield state
