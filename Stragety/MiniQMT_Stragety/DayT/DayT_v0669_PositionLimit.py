# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_limits.py -q
# 离线回测 python -m backtest.fiber_limits study 后 python -m backtest.fiber_limits report
# 无实盘入口，详见 DayT_v0669_PositionLimit.md。80日低点涨80%后峰值回落17.5%退出，
# 回落47.5%站回MA6或创新高再入。09:35 买后最多300或400股，另测限制至200股，
# 昨收不低于MA20或账户权益超过期初时分别解限。上限下降不卖出，周期卖出优先。

RULES = ('fixed300','fixed400','trend','profit')


class PositionLimit:
    def __init__(self, rule, above, initial):
        self.rule = rule
        self.above = above
        self.initial = initial

    def orders(self, i, planned, shares, cash, quote):
        if planned[0] <= 0:
            return planned
        if self.rule == 'trend' and self.above[i]:
            return planned
        if self.rule == 'profit' and cash[0] + shares[0]*quote > self.initial:
            return planned
        limit = {'fixed300':300, 'fixed400':400, 'trend':200, 'profit':200}[self.rule]
        return planned.clip(max=max(0, limit-shares[0]))
