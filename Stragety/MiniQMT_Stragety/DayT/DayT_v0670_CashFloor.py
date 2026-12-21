# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_floor.py -q
# 离线回测 python -m backtest.fiber_floor study，随后同模块 recent、report
# 无实盘入口，详见 DayT_v0670_CashFloor.md。80日低点上涨80%后峰值回落17.5%退出，
# 回落47.5%站回MA6或创新高再入。09:35 买入前留周期初现金20%、清仓最高净利50%
# 或两者较高值。仅清仓后更新，原卖出优先。
from Stragety.MiniQMT_Stragety.core.fiber_cycle import quantity

RULES = ('cash20','gain50','combined')


class CashFloor:
    def __init__(self, rule, initial, cash):
        self.rule = rule
        self.initial = initial
        self.reserve = .2*cash if rule != 'gain50' else 0.
        self.protected = 0.
        self.in_position = True
        self.reductions = 0
        self.cash_ratio = 0.

    def orders(self, i, planned, shares, cash, quote):
        self.cash_ratio += cash[0]/(cash[0]+shares[0]*quote)
        if self.in_position and shares[0] == 0:
            self.protected = max(self.protected, .5*(cash[0]-self.initial))
            self.reserve = .2*cash[0] if self.rule != 'gain50' else 0.
            if self.rule != 'cash20':
                self.reserve = max(self.reserve,self.protected)
        self.in_position = shares[0] > 0
        if planned[0] <= 0 or self.reserve == 0:
            return planned
        allowed = quantity(True, shares, cash-self.reserve, quote, 0, True)
        if allowed[0] < planned[0]:
            self.reductions += 1
            return allowed
        return planned
