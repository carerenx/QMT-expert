# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_cycle.py -q
# 离线筛选 python -m backtest.fiber_cycle search（数据准备和参数见 DayT_v0652_FiberCycle.md）
# 逐日核验 python -m backtest.fiber_cycle verify（不联网、无实盘入口）
# 仅601869.SH。80日低收盘上涨80%后跟踪最高收盘，跌17.5%退出，跌47.5%站回MA6或创新高再入。
# 次日09:35按现金买足整手或卖可用仓，一次限价±0.3%，未成交余单下一分钟撤销。

from collections import deque
import math

from Stragety.MiniQMT_Stragety.core.fiber_cycle import quantity, transition


# window, rise, stop, reset, confirm, floor, reinvest
FROZEN = (120, 1., .20, .45, 5, 0, True)
RETURN_LEADER = (80, .8, .175, .50, 5, 0, True)
STRESS_LEADER = (80, .8, .175, .475, 5, 0, True)
PARAMETERS = (80, .8, .175, .475, 6, 0, True)


class FiberCycle:
    """One instance per continuous account. Replay completed closes in date order."""

    def __init__(self, parameters=PARAMETERS):
        self.parameters = parameters
        self.closes = deque(maxlen=parameters[0])
        self.day = ''
        self.last_order_day = ''
        self.previous = None
        self.peak = 0.
        self.invested = True

    def close_session(self, day, close, dividend=0.):
        if day <= self.day or not math.isfinite(close) or close <= 0:
            raise ValueError('invalid or repeated session')
        if not math.isfinite(dividend) or dividend < 0 or (dividend and (not self.previous or dividend >= self.previous)):
            raise ValueError('invalid cash dividend')
        # Chain only returns observable at this close, never use a future adjustment.
        index = close if not self.closes else self.closes[-1] * close / (self.previous - dividend)
        self.closes.append(index)
        self.previous = close
        self.day = day
        window, rise, stop, reset, confirm, _, _ = self.parameters
        if len(self.closes) < window:
            return
        if self.invested:
            if self.peak or index >= min(self.closes) * (1 + rise):
                self.peak = max(self.peak, index)
                if index <= self.peak * (1 - stop):
                    self.invested = False
        elif (index > self.peak or (index <= self.peak * (1 - reset)
                and index >= sum(list(self.closes)[-confirm:]) / confirm)):
            self.invested = True
            self.peak = 0.

    def plan(self, day, hhmm, quote, shares, available, cash):
        if hhmm != 935 or day <= self.day or day <= self.last_order_day or not self.day:
            return 0, None
        if not math.isfinite(quote) or quote <= 0 or not math.isfinite(cash) or cash < 0 or not 0 <= available <= shares:
            raise ValueError('invalid account or quote')
        self.last_order_day = day
        if self.invested:
            limit = round(quote * 1.003, 2)
            size = int(max(0., cash - 5.) / (limit * 1.00026 * 100)) * 100
        else:
            limit = round(quote * .997, 2)
            size = -(available // 100 * 100)
        return (size, limit) if size else (0, None)
