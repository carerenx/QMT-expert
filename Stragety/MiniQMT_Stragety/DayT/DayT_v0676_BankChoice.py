# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_choice.py -q
# 离线回测 python -m backtest.fiber_choice collect 后同模块 study、exclude、reserve、report
# 无实盘入口，详见 DayT_v0676_BankChoice.md。主股80日低点涨80%后峰值回撤17.5%退出，
# 深跌47.5%站回MA6或创新高恢复。主股空仓时固定副股或选昨收≥MA20、20日波动≤2%
# 中波动最低者，09:31用现金50%或100%买一次，主股恢复先卖。对照当日与次日可用。
import numpy as np

CODES = ('601988.SH','000001.SZ','600036.SH')


def select(banks,exclude=False):
    first = 1 if exclude else 0
    risks = np.stack([np.where(banks[c]['eligible'],banks[c]['risk'],np.inf) for c in CODES[first:]])
    return first+np.argmin(risks,axis=0)


class BankChoice:
    def __init__(self, legs, choices, delay):
        self.legs = legs
        self.choices = choices
        self.delay = delay
        self.pending = 0.
        self.active = 0
        self.bank = legs[0].bank

    def session(self,i,cash,primary,target,slip):
        cash += self.pending
        self.pending = 0.
        if not self.legs[self.active].shares and not primary and not target:
            self.active = self.choices[i]
        leg = self.legs[self.active]
        held = leg.shares
        balance,marks,fee = leg.session(i,cash,primary,target,slip)
        if self.delay and leg.shares<held:
            order = leg.orders[-1]
            self.pending = -order['qty']*order['price']-fee
            balance -= self.pending
            marks += self.pending
        return balance,marks,fee
