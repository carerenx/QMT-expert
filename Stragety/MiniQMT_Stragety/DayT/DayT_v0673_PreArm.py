# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_prearm.py -q
# 离线回测 python -m backtest.fiber_prearm study 后同模块 recent、report
# 无实盘入口，详见 DayT_v0673_PreArm.md。首次80日低点涨80%前，60日峰值回撤20%且
# 跌破MA60时暂停加仓或减半，脱离弱势并站回MA20恢复，另测减半后站回MA60。
# 首次激活后峰值回撤17.5%退出，深跌47.5%站回MA6或创新高再入。次日09:35决策。
import numpy as np

RULES = ('pause','half20','half60')


def signals(history):
    ma20 = history.rolling(20).mean()
    ma60 = history.rolling(60).mean()
    weak = (history <= .8*history.rolling(60).max()) & (history < ma60)
    armed = history >= 1.8*history.rolling(80).min()
    return np.column_stack([armed,weak,history>=ma20,history>=ma60])[59:]


class PreArm:
    def __init__(self, rule, flags, stop):
        self.rule = rule
        self.flags = flags
        self.stop = stop
        self.floor = None
        self.entries = 0

    def orders(self, i, planned, shares, cash, quote):
        if i >= self.stop:
            return planned
        if self.flags[i,1]:
            if self.floor is None:
                self.entries += 1
                self.floor = shares[0]
                if self.rule != 'pause':
                    self.floor -= (shares[0]//200)*100
        elif self.flags[i,3 if self.rule=='half60' else 2]:
            self.floor = None
        if self.floor is None:
            return planned
        return np.minimum(self.floor-shares,0)
