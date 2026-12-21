# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_timing.py -q
# 离线回测 python -m backtest.fiber_timing develop 后 python -m backtest.fiber_timing validate
# 无实盘入口，详见 DayT_v0667_AddTiming.md。80日低点涨80%后峰值回落17.5%退出，
# 回落47.5%站回MA6或创新高再入。09:35 已持仓加买分别试一手5%缓冲最多等3日、
# 昨收不低于MA20、过去5日收益非负。空仓首买与卖出不变。
import numpy as np
from Stragety.MiniQMT_Stragety.core.fiber_cycle import quantity


class Timing:
    def __init__(self, history, rules):
        self.rules = np.asarray(rules)
        self.start = np.full(len(rules), -1)
        self.previous = np.zeros(len(rules))
        self.above = (history >= history.rolling(20).mean()).to_numpy()[59:]
        self.rising = (history >= history.shift(5)).to_numpy()[59:]
        self.reduced = np.zeros(len(rules), dtype=int)

    def orders(self, i, planned, shares, cash, quote):
        adding = (shares > 0) & (planned > 0)
        reset = (shares != self.previous) | (planned < 0) | (shares == 0)
        self.previous = shares.copy()
        self.start[reset] = -1
        self.start[adding & (self.start < 0)] = i
        waiting = adding & (self.rules == 'wait') & (i - self.start < 3)
        buffered = quantity(True, shares, cash - 5*quote, quote, 0, True)
        orders = np.where(waiting, buffered, planned)
        pause = ((self.rules == 'trend') & ~self.above[i]) | ((self.rules == 'pause') & ~self.rising[i])
        orders[adding & pause] = 0
        self.reduced += orders < planned
        return orders
