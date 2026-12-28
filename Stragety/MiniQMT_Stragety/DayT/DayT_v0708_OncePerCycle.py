# 离线检查 python -m pytest -q tests/test_fiber_once_cycle.py
# 离线回测 python -m backtest.fiber_once_cycle，无实盘入口。详见 DayT_v0708_OncePerCycle.md。
# 80 日低收盘上涨 80% 后跟踪峰值，连续 10 日低于峰值且回落 12.5% 时减半，手数向下取整。
# 每轮仅一次减仓计划，突破解除上限。回落 17.5% 清仓重置，突破或跌 47.5% 且达到 MA6 再入。
# 次日 09:35 限价 ±0.3%，09:36 撮合。


class OncePerCycle:
    def __init__(self):
        self.used = False
        self.age = 0
        self.cap = None
        self.ready = False

    def close(self, close, prior_peak, was_full, invested, peak):
        if not invested:
            self.used = False
        if not invested or not was_full or not peak or close > prior_peak:
            self.cap = None
        if not was_full or not invested or not peak or close >= peak:
            self.age = 0
        else:
            self.age += 1
        self.ready = self.age >= 10 and close <= peak * .875
        return invested, peak

    def orders(self, i, planned, shares, cash, quote):
        if not self.used and self.ready and shares[0] >= 200:
            self.used = True
            self.cap = shares[0] - 100 * int(shares[0] // 200)
        if self.cap is not None:
            planned[0] = min(planned[0], self.cap - shares[0])
        return planned

    def buy(self, price):
        # Only completed closes can release the cap.
        pass
