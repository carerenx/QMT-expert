# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_minute.py -q
# 离线回测 python -m backtest.fiber_minute develop 后同模块 validate、cap
# 无实盘入口，详见 DayT_v0668_AddMinute.md。80日低点涨80%后峰值回落17.5%退出，
# 回落47.5%站回MA6或创新高再入。仅09:35可加仓时等回落0.5%、低于量加权收盘均价0.5%
# 或回落0.5%后反弹0.2%，三选一，最晚10:00信号，次分钟开盘限价成交。cap另限09:35报价+0.3%。
import numpy as np


def signal(b, i, rule):
    prices = b['mark'][i,:30]
    volume = b['volume'][i,:30]
    low = np.minimum.accumulate(prices[4:])
    if rule == 'dip':
        hits = prices[4:] <= prices[4]*.995
    elif rule == 'weighted':
        mean = np.cumsum(prices*volume)[4:] / np.cumsum(volume)[4:]
        hits = prices[4:] <= mean*.995
    elif rule == 'bounce':
        hits = (low <= prices[4]*.995) & (prices[4:] >= low*1.002)
    else:
        raise ValueError(rule)
    indices = np.flatnonzero(hits & (volume[4:] >= 100))
    return 4 + int(indices[0]) if len(indices) else 29
