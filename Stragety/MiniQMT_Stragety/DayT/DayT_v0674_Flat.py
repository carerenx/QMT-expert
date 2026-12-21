# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_flat.py -q
# 离线回测 python -m backtest.fiber_flat study 后同模块 recent、report、continuous
# 无实盘入口，详见 DayT_v0674_Flat.md。80日低点涨80%后跟踪峰值，回落17.5%退出，
# 深跌47.5%站回MA6或创新高再入。分测退出保留100股，以及清仓后收盘突破此前20日
# 最高收盘且MA20高于五日前时提前再入。使用已完成收盘，次日09:35下单。
import numpy as np

FLOOR = 100


def indicators(history):
    ma20 = history.rolling(20).mean()
    breakout = (history > history.shift().rolling(20).max()) & (ma20 > ma20.shift(5))
    return np.column_stack([history,history.rolling(80).min(),history.rolling(6).mean(),breakout])[59:]


def targets(values,start,end,early):
    state = np.full(len(values),2,dtype=int)
    peak = 0.
    invested = True
    for i in range(start,end):
        price,low,fast,breakout = values[i]
        if invested:
            if peak or price >= 1.8*low:
                peak = max(price,peak)
                if price <= peak*.825:
                    invested = False
        elif price > peak or (price <= peak*.525 and price >= fast) or (early and breakout):
            invested = True
            peak = 0.
        state[i] = 2 if invested else 0
    return state
