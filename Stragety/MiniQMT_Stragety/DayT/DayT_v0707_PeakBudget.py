# 离线检查 python -m pytest -q tests/test_fiber_peak_budget.py
# 离线回测 python -m backtest.fiber_peak_budget，无实盘入口。详见 DayT_v0707_PeakBudget.md。
# 80 日低收盘上涨 80% 跟踪峰值，连续 10 日低于峰值且回落 12.5% 后最多减半。
# 按旧峰（另测上浮 5%）预留买回资金，突破解锁。跌 17.5% 退出，突破或跌 47.5% 且达到 MA6 再入。
# 次日 09:35 限价 ±0.3%，09:36 撮合。仅使用当日参考昨收换算旧峰。

import numpy as np


def affordable_trim(shares, cash, quote, peak_price):
    sell = 100 * np.round(quote * .997, 2)
    proceeds = sell - max(5., sell * .00025) - sell * .00051
    buy = 100 * np.round(peak_price * 1.003, 2)
    gap = buy * 1.00026 + 5 - proceeds
    half = int(shares // 200)
    return 100 * (half if gap <= 0 else min(half, int(cash // gap)))


class PeakBudget:
    def __init__(self, previous, buffer=0.):
        self.previous = previous
        self.buffer = buffer
        self.age = 0
        self.cap = None
        self.ready = False

    def close(self, close, prior_peak, was_full, invested, peak):
        if not invested or not was_full or not peak or close > prior_peak:
            self.cap = None
        if not was_full or not invested or not peak or close >= peak:
            self.age = 0
        else:
            self.age += 1
        self.ready = self.age >= 10 and close <= peak * .875
        if self.ready:
            self.ratio = peak / close
        return invested, peak

    def orders(self, i, planned, shares, cash, quote):
        if self.cap is None and self.ready and shares[0] >= 200:
            peak_price = self.previous[i] * self.ratio * (1 + self.buffer)
            sold = affordable_trim(shares[0], cash[0], quote, peak_price)
            if sold:
                self.cap = shares[0] - sold
        if self.cap is not None:
            planned[0] = min(planned[0], self.cap - shares[0])
        return planned

    def buy(self, price):
        pass
