# 离线检查 python -m pytest -q tests/test_fiber_partial_breakout.py
# 离线回测 python -m backtest.fiber_partial_breakout，无实盘入口。详见 DayT_v0702_PartialBreakout.md。
# 80 日涨 80% 后回撤 17.5% 退出，创新高或深跌 47.5% 达 MA6 恢复。
# 半仓后再跌 8% 内有望多买一手时等目标或 20 日。昨收比首笔成交涨 5% 时，
# 09:35 只额外尝试补一手，次分钟撮合，余款继续等，周期退出优先。


class PartialBreakout:
    def __init__(self, gap, mode='one'):
        self.gap = gap
        self.mode = mode

    def close(self, close, prior_peak, was_full, invested, peak):
        self.last = close
        return self.gap.close(close, prior_peak, was_full, invested, peak)

    def buy(self, price):
        first = self.gap.pending
        self.gap.buy(price)
        if first and self.gap.active is not None:
            self.anchor = price

    def orders(self, i, planned, shares, cash, quote):
        original = planned[0]
        planned = self.gap.orders(i, planned, shares, cash, quote)
        event = self.gap.active
        if event is None or 'attempt' in event or self.last / self.anchor < 1.05:
            return planned
        blocked = int(original - planned[0])
        if blocked < 100 or (self.mode == 'reserve' and blocked < 200):
            return planned
        extra = 100
        if self.mode == 'half':
            extra = ((blocked // 100 + 1) // 2) * 100
        elif self.mode == 'all_once':
            extra = blocked
        event.update(attempt=i, blocked=blocked, normal=int(planned[0]), extra=extra)
        planned[0] += extra
        return planned
