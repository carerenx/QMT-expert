# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_guard.py -q
# 离线回测 python -m backtest.fiber_guard develop 和 python -m backtest.fiber_guard validate
# 无实盘入口，详见 DayT_v0656_BreakoutGuard.md。
# 80日低点涨80%后跟踪峰值，回撤17.5%退出，深跌47.5%站回MA6或创新高恢复。
# 仅突破后首笔买回成交起10/20日，收盘跌破旧峰或较成交价跌5%/10%退出，观察高点为新峰。
# 次日09:35整手限价±0.3%，失败退出后仍按突破或深跌恢复。

RULES = {f'{days}_{level}': (days, level) for days in (10, 20) for level in (0, 5, 10)}


class BreakoutGuard:
    def __init__(self, days, level):
        self.days = days
        self.level = level
        self.pending = False
        self.remaining = 0
        self.high = 0.
        self.stops = 0
        self.starts = 0

    def close(self, price, prior_peak, was_full, full, peak):
        if not full:
            self.pending = False
            self.remaining = 0
        elif not was_full:
            self.pending = price > prior_peak
            self.old_peak = prior_peak
            self.high = price
        elif self.pending or self.remaining:
            self.high = max(price, self.high)
            if self.remaining:
                self.remaining -= 1
                failed = price < self.old_peak if self.level == 0 else price <= self.limit
                if failed:
                    self.stops += 1
                    self.remaining = 0
                    return False, self.high
        return full, peak

    def buy(self, adjusted_price):
        if self.pending:
            self.starts += 1
            self.pending = False
            self.remaining = self.days
            self.limit = adjusted_price * (1 - self.level/100)
