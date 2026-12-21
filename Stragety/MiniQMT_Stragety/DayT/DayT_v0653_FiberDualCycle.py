# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_cycle.py -q
# 回测 python -m backtest.fiber_cycle dual （数据说明见 DayT_v0653_FiberDualCycle.md）
# 601869.SH，120日低点翻倍启用慢周期，回撤20%退出，回撤45%站回MA5或创新高恢复。
# 非慢周期以20日涨40%后回撤5%减仓，跌45%或创新高恢复。仅09:35单次模拟限价，无实盘入口。

import numpy as np

from Stragety.MiniQMT_Stragety.core.fiber_cycle import transition

SLOW = (120, 1., .20, .45, 5, 0, True)
FAST = (20, .4, .05, .45, 1, 0, True)


def overlay(previous, fast_peak, slow_peak, price, low, average, rise, stop, reset):
    active, peak = transition(previous, fast_peak, price, low, average, rise, stop, reset)
    return active | (slow_peak > 0), np.where(slow_peak > 0, 0., peak)
