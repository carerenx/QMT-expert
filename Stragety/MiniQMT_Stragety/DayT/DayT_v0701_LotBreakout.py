# 离线检查 python -m pytest -q tests/test_fiber_lot_breakout.py
# 离线回测 python -m backtest.fiber_lot_breakout，无实盘入口。详见 DayT_v0701_LotBreakout.md。
# 80 日涨 80% 跟踪峰值，回撤 17.5% 退出，破旧峰或深跌 47.5% 达 MA6 恢复。
# 恢复时若先买一半后回落 8% 内能多买一手，等目标或 20 日。
# 昨收较首笔调整成交价涨 5% 提前解限，09:35 限价、次分钟撮合，周期退出优先。


class LotBreakout:
    def __init__(self, gap, previous, rise=.05, confirm=1, use_quote=False):
        self.gap = gap
        self.previous = previous
        self.rise = rise
        self.confirm = confirm
        self.use_quote = use_quote
        self.count = 0

    def close(self, close, prior_peak, was_full, invested, peak):
        self.last = close
        return self.gap.close(close, prior_peak, was_full, invested, peak)

    def buy(self, price):
        first = self.gap.pending
        self.gap.buy(price)
        if first and self.gap.active is not None:
            self.anchor = price
            self.count = 0

    def orders(self, i, planned, shares, cash, quote):
        original = planned[0]
        planned = self.gap.orders(i, planned, shares, cash, quote)
        event = self.gap.active
        if event is None:
            return planned
        observed = self.last
        if self.use_quote:
            observed *= quote / self.previous[i]
        if observed / self.anchor >= 1 + self.rise:
            self.count += 1
        else:
            self.count = 0
        if self.count >= self.confirm:
            event.update(reason='breakout', release=i, extra_order=original-planned[0])
            self.gap.active = None
            planned[0] = original
        return planned
