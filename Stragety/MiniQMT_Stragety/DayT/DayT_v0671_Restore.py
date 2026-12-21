# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_restore.py -q
# 离线回测 python -m backtest.fiber_restore study 后同模块 recent、report、high
# 无实盘入口，详见 DayT_v0671_Restore.md。80日低点涨80%后峰值回落17.5%卖出，
# 回落47.5%站回MA6或创新高再入。09:35 买入优先补至200股，超出部分受清仓最高
# 盈利50%预留约束；trend 组昨收不低于MA20时改留25%。不因预留卖出。
from Stragety.MiniQMT_Stragety.core.fiber_cycle import quantity


class Restore:
    def __init__(self, rule, initial, above):
        self.rule = rule
        self.initial = initial
        self.above = above
        self.peak_gain = 0.
        self.restored = 0
        self.reduced = 0

    def orders(self, i, planned, shares, cash, quote):
        if shares[0] == 0:
            self.peak_gain = max(self.peak_gain, cash[0]-self.initial)
        if planned[0] <= 0 or not self.peak_gain:
            return planned
        fraction = .25 if self.rule == 'trend' and self.above[i] else .5
        spendable = cash - fraction*self.peak_gain
        allowed = quantity(True, shares, spendable, quote, 0, True)
        core = min(planned[0],max(0,200-shares[0]))
        if core > allowed[0]:
            allowed[0] = core
            self.restored += 1
        if allowed[0] < planned[0]:
            self.reduced += 1
        return allowed
