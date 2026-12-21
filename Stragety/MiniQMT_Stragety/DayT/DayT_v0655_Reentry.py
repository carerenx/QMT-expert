# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_reentry.py -q
# 离线研究 python -m backtest.fiber_reentry develop 和 python -m backtest.fiber_reentry validate
# 仅研究，无实盘入口。详见 DayT_v0655_Reentry.md。
# 80日低点上涨80%后跟踪峰值，回撤17.5%退出，深跌47.5%站回MA6恢复。
# 替代创新高买回的条件为三日确认、1.5倍量、回踩、仅深跌或恢复到峰值90%且站上MA20。
# 只用已完成收盘，次日09:35整手限价±0.3%，规则由研究程序独立指定。

RULES = ('three', 'volume', 'retest', 'deep', 'early')


def targets(history, volume, rule):
    if rule not in RULES + ('original',):
        raise ValueError(rule)
    low = history.rolling(80).min()
    ma6 = history.rolling(6).mean()
    ma20 = history.rolling(20).mean()
    ratio = volume / volume.shift().rolling(20).mean()
    peak = 0.
    full = True
    streak = 0
    crossed = False
    for price, bottom, fast, slow, multiple in zip(history, low, ma6, ma20, ratio):
        if full:
            if peak or price >= bottom * 1.8:
                peak = max(peak, price)
                if price <= peak * .825:
                    full = False
                    streak = 0
                    crossed = False
        else:
            high = price > peak
            streak = streak + 1 if high else 0
            deep = price <= peak * .525 and price >= fast
            enter = (deep or (rule == 'original' and high)
                     or (rule == 'three' and streak >= 3)
                     or (rule == 'volume' and high and multiple >= 1.5)
                     or (rule == 'retest' and crossed and peak*.97 <= price <= peak)
                     or (rule == 'early' and price >= peak*.90 and price > slow))
            crossed = crossed or high
            if enter:
                full = True
                peak = 0.
        yield 2 if full else 0
