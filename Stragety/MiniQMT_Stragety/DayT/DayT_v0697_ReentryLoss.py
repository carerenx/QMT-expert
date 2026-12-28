# 离线检查 python -m pytest -q tests/test_fiber_reentry_loss.py
# 离线回测 python -m backtest.fiber_reentry_loss，无实盘入口。详见 DayT_v0697_ReentryLoss.md。
# 沿用 80 日涨 80% 激活、回撤 17.5% 退出、突破旧峰或深跌 47.5% 站上 MA6 恢复。
# 实际空仓再买后，未激活且昨收较调整后首笔买价跌 10%，次日 09:35 减半（保留整手向下取整）。
# 收复买价或启动峰值跟踪后解限。每轮最多一次，原周期退出优先。09:36 模拟成交。

class ReentryLoss:
    def __init__(self, loss=.10, liquidate=False):
        self.loss = loss
        self.liquidate = liquidate
        self.pending = False
        self.cost = None
        self.limit = None
        self.used = False
        self.triggers = []

    def close(self, close, prior_peak, was_full, invested, peak):
        self.price = close
        self.entry = invested and not was_full
        self.armed = peak > 0
        if not invested:
            self.pending = False
            self.cost = None
            self.limit = None
            self.used = False
        return invested, peak

    def buy(self, price):
        if self.pending:
            self.cost = price
            self.pending = False

    def orders(self, i, planned, shares, cash, quote):
        if self.entry and shares[0] == 0:
            self.pending = True
        if self.cost is None:
            return planned
        if self.armed or self.price >= self.cost:
            self.limit = None
        elif not self.used and self.price <= self.cost * (1 - self.loss):
            self.limit = 0 if self.liquidate else int(shares[0] // 200) * 100
            self.triggers.append(i)
            self.used = True
        if self.limit is not None:
            planned[0] = min(planned[0], self.limit - shares[0])
        return planned
