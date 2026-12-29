# 离线检查 python -m pytest -q tests/test_fiber_partial_restore.py
# 离线回测 python -m backtest.fiber_partial_restore，无实盘入口。详见 DayT_v0714_PartialRestore.md。
# 80 日低收盘涨 80% 后跟踪峰值，跌 17.5% 清仓，突破或跌 47.5% 且达到 MA6 恢复。
# 清空后若无法恢复原股数，先买可负担手数的一半向上取整。余款等可补齐原股数时解锁。
# 新清仓信号结束限制。次日 09:35 限价 ±0.3%，09:36 撮合。


class PartialRestore:
    def __init__(self):
        self.invested = True
        self.inventory = 0
        self.cap = None

    def close(self, close, prior_peak, was_full, invested, peak):
        if was_full and not invested:
            self.inventory = 0
            self.cap = None
        self.invested = invested
        return invested, peak

    def orders(self, i, planned, shares, cash, quote):
        held = int(shares[0])
        if not self.invested:
            self.inventory = max(self.inventory, held)
        elif self.inventory:
            if self.cap is None and held > 0:
                # A partial liquidation never created a flat account.
                self.inventory = 0
            elif held + planned[0] >= self.inventory:
                if self.cap is not None:
                    self.cap = None
                    self.inventory = 0
            elif planned[0] > 0:
                if self.cap is None:
                    self.cap = 100 * ((int(planned[0]) // 100 + 1) // 2)
                planned[0] = min(planned[0], max(0, self.cap - held))
        return planned

    def buy(self, price):
        if self.cap is None:
            self.inventory = 0
