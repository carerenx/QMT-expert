# 离线运行 python -m backtest.fiber_cost_reserve，无实盘入口。详见 DayT_v0698_CostReserve.md。
# 沿用 80 日涨 80% 后回撤 17.5% 退出，破旧峰或深跌 47.5% 达 MA6 恢复。
# 买回后未激活且昨收比首笔成交跌 10% 时，最多减半，收复买价或激活解限。
# 每日 09:35 以调整首买价和现价较高者上浮 5% 预算补齐原股数，09:36 模拟成交。

class CostReserve:
    def __init__(self, cycle, size_sale, previous, margin):
        self.cycle = cycle
        self.size_sale = size_sale
        self.previous = previous
        self.margin = margin
        self.original = None
        self.active = set()

    def orders(self, i, planned, shares, cash, quote):
        planned = self.cycle.orders(i, planned, shares, cash, quote)
        if self.cycle.limit is None:
            self.original = None
            return planned
        self.active.add(i)
        if self.original is None:
            self.original = shares[0]
        if planned[0] < 0:
            adjusted = self.cycle.cost * self.previous[i] / self.cycle.price
            sold = max(0, self.original - shares[0])
            if self.margin == 'pause':
                planned[0] = 0
            elif self.margin is not None:
                planned[0] = -self.size_sale(-planned[0], sold, cash[0], quote, adjusted, self.margin)
        return planned
