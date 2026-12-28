# 离线检查 python -m pytest -q tests/test_fiber_expiry_price.py
# 离线运行 python -m backtest.fiber_expiry_price，无实盘入口。详见 DayT_v0703_ExpiryPrice.md。
# 80 日涨 80% 跟踪峰值，回撤 17.5% 退出，破旧峰或深跌 47.5% 达 MA6 恢复。
# 半仓后 8% 回落内有望多买一手时等待 20 日。到期后再限价 20 日，
# 09:35 买入限价高于调整首买价 5% 则暂停，次分钟撮合，周期退出优先。
import numpy as np


class ExpiryPrice:
    def __init__(self, gap, previous, premium=.05, duration=20):
        self.gap = gap
        self.previous = previous
        self.premium = premium
        self.duration = duration
        self.expiry = None
        self.blocked = []

    def close(self, close, prior_peak, was_full, invested, peak):
        self.last = close
        if not invested:
            self.expiry = None
        return self.gap.close(close, prior_peak, was_full, invested, peak)

    def buy(self, price):
        first = self.gap.pending
        self.gap.buy(price)
        if first and self.gap.active is not None:
            self.anchor = price

    def orders(self, i, planned, shares, cash, quote):
        event = self.gap.active
        planned = self.gap.orders(i, planned, shares, cash, quote)
        if event is not None and event['reason'] == 'timeout':
            self.expiry = (i, event['target'])
        if self.expiry is None:
            return planned
        start, target = self.expiry
        if shares[0] >= target or (self.duration is not None and i - start >= self.duration):
            self.expiry = None
        elif planned[0] > 0:
            limit = np.round(quote * 1.003, 2)
            basis = self.anchor * self.previous[i] / self.last
            if limit / basis > 1 + self.premium:
                self.blocked.append((start, i, limit, basis, int(planned[0])))
                planned[0] = 0
        return planned
