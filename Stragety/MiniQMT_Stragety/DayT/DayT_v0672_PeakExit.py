# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_peak.py -q
# 离线回测 python -m backtest.fiber_peak study 后同模块 recent、report
# 离线拆分 python -m backtest.fiber_peak study split 后同模块 recent split、report split
# 离线新样本 python -m backtest.fiber_peak collect 后同模块 fresh，strict 仍须在深跌区且反弹5%。
# 无实盘入口，详见 DayT_v0672_PeakExit.md。80日低点涨80%后自峰回落17.5%退出，
# 深跌47.5%站回MA6或创新高再入，次日09:35下单。四个独立变体：峰值日5倍20日
# 波动率限12%—25%；回落10%且破MA20减半；峰值收盘≥MA20>MA60改25%；
# 深跌后要求低点反弹5%且站回MA6，仍保留创新高再入。
import numpy as np

RULES = ('vol','trim','strong','bounce')


def features(history):
    low = history.rolling(80).min()
    fast = history.rolling(6).mean()
    middle = history.rolling(20).mean()
    slow = history.rolling(60).mean()
    width = (5*history.pct_change().rolling(20).std()).clip(.12,.25)
    return np.column_stack([history,low,fast,middle,slow,width])[59:]


def targets(values,start,end,rule):
    out = np.full(len(values),2,dtype=int)
    state = 2
    peak = 0.
    trough = 0.
    stop = .175
    for i in range(start,end):
        price,low,fast,middle,slow,width = values[i]
        if state == 0:
            deep = price <= peak*(1-.475)
            recover = deep and price >= fast
            if rule in ('bounce','latch','strict'):
                if deep or trough:
                    trough = min(trough,price) if trough else price
                recover = trough > 0 and price >= fast
                if rule != 'latch':
                    recover = recover and price >= trough*1.05
                if rule == 'strict':
                    recover = recover and deep
            if price > peak or recover:
                state = 2
                peak = 0.
                trough = 0.
        elif peak or price >= low*1.8:
            if price > peak:
                peak = price
                state = 2
                if rule == 'vol':
                    stop = width
                if rule == 'strong':
                    stop = .25 if price >= middle > slow else .175
            if price <= peak*(1-stop):
                state = 0
            elif rule == 'trim' and price <= peak*.90 and price < middle:
                state = -1
        out[i] = state
    return out
