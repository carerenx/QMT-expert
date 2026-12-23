# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_cycle.py -q
# 离线筛选 python -m backtest.fiber_cycle search（数据准备和参数见 DayT_v0652_FiberCycle.md）
# 逐日核验 python -m backtest.fiber_cycle verify（离线）
# 本地检查 python run_bigqmt.py --bridge pipe --strategy Stragety/MiniQMT_Stragety/DayT/DayT_v0652_FiberCycle.py --check
# 只看信号 python run_bigqmt.py --bridge pipe --strategy Stragety/MiniQMT_Stragety/DayT/DayT_v0652_FiberCycle.py --mode signal
# 实盘确认 python run_bigqmt.py --bridge pipe --strategy Stragety/MiniQMT_Stragety/DayT/DayT_v0652_FiberCycle.py --mode live
# 仅601869.SH。80日低收盘上涨80%后跟踪最高收盘，跌17.5%退出，跌47.5%站回MA6或创新高再入。
# 次日09:35按全部可用现金买整手或卖可用整手，限信号分钟量1%，限价±0.3%，09:36撤余单。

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


def live_cycle():
    """2020-01-02 onward, end of 2026-12-15. Signal state only, never simulated assets."""
    cycle = FiberCycle()
    cycle.day = '20261215'
    cycle.previous = 250.
    cycle.closes.extend([
        409.55577813079157, 368.6002003177124, 382.22358855793374, 388.5226563779224,
        405.18125982382946, 421.54067090508903, 414.6165047518191, 456.0760181386821,
        451.31031118751184, 447.2605288231765, 427.4497201068765, 435.7523082258437,
        420.42938497925564, 404.76452760164193, 427.962621303415, 445.4226328689135,
        472.32857480399616, 465.60743204102283, 506.47924614018547, 491.167008335192,
        493.6674016683172, 492.59885750886195, 499.042178790377, 486.1769071105361,
        490.451083748357, 487.897263207259, 489.2756851729562, 468.0223418413916,
        421.24147854044156, 435.91258984976184, 439.34261660161314, 420.99571338376677,
        414.4562231279007, 387.00532367149583, 395.8742401949743, 381.8976825892998,
        355.9320595145377, 354.2223888594093, 363.3050142147788, 362.3326390296745,
        374.8452911368953, 343.43009284891144, 344.87262746417605, 318.21245068576803,
        309.35421960388413, 320.9372382923789, 292.35368202695145, 270.213447043039,
        292.2468276110059, 269.6684895217169, 290.10973929209547, 280.86683231280773,
        256.45059826925564, 271.4102165016289, 270.7556730048866, 297.82802123899785,
        288.23520343428305, 268.8027727359178, 241.95575914822606, 232.19125780338211,
        237.34176400725585, 233.81152121335074, 218.7892114520524, 225.4204881895398,
        222.86669553011905, 212.56568312237164, 216.01008414621222, 237.6100195387076,
        261.36672940407516, 275.87398854498616, 303.46138739948475, 304.0730100111947,
        280.1660770482142, 268.04092702659483, 277.49425195495473, 270.2942734907896,
        280.0051237293431, 269.1997909224663, 267.16104888343295, 268.2555314517561,
    ])
    return cycle


if __name__ == '__main__':
    from Stragety.MiniQMT_Stragety.DayT.infra.fiber_execution import main

    main(live_cycle)
