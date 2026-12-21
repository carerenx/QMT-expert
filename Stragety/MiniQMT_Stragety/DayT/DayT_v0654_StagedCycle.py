# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_staged.py -q
# 离线回放 python -m backtest.fiber_staged develop 及 python -m backtest.fiber_staged validate
# 仅研究，无实盘入口。详见 DayT_v0654_StagedCycle.md。
# 80日低点涨80%后跟踪收盘峰值，回撤17.5%退出，可要求跌破MA20或先减半至回撤25%。
# 深跌47.5%站回MA6或创新高恢复，可在跌35%站回MA6先补半仓。次日09:35整手限价±0.3%。

from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    trend: bool = False
    trim: bool = False
    scale_in: bool = False


def targets(history, rule):
    """One instruction per completed close. -1 means trimming, +1 rebuilding, 2 full, 0 flat."""
    low = history.rolling(80).min()
    ma6 = history.rolling(6).mean()
    ma20 = history.rolling(20).mean()
    peak = 0.
    state = 2
    for price, bottom, fast, slow in zip(history, low, ma6, ma20):
        if state == 2:
            if peak or price >= bottom * 1.8:
                peak = max(price, peak)
                if price <= peak * .825 and (not rule.trend or price < slow):
                    state = -1 if rule.trim and price > peak * .75 else 0
        elif price > peak or (price <= peak * .525 and price >= fast):
            state = 2
            peak = 0.
        elif state == -1 and price <= peak * .75:
            state = 0
        elif state == 0 and rule.scale_in and price <= peak * .65 and price >= fast:
            state = 1
        yield state


def half_target(state, shares, affordable):
    if state == -1:
        return int(shares // 200) * 100
    return shares + int(affordable // 200) * 100
