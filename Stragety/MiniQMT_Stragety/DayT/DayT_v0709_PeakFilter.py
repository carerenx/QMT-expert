# 离线检查 python -m pytest -q tests/test_fiber_peak_filter.py
# 离线回测 python -m backtest.fiber_peak_filter，无实盘入口。详见 DayT_v0709_PeakFilter.md。
# 80 日低收盘涨 80% 后跟踪峰值，连续 10 日低于峰值且回撤 12.5% 时每峰仅判断一次。
# 近 5 日均量不低于此前 20 日且 MA20 低于 5 日前才减半，卖出手数向下取整，突破解锁。
# 回撤 17.5% 清仓，突破或回落 47.5% 且达到 MA6 再入。次日 09:35 限价 ±0.3%，09:36 撮合。

import pandas as pd


def filters(history, volume):
    # history[59+i] is the completed close before session i. Volume starts on session 0.
    ma = history.rolling(20).mean()
    falling = (ma < ma.shift(5)).to_numpy()[59:]
    daily = pd.Series(volume.sum(axis=1)).shift(1)
    active = (daily.rolling(5).mean() >= daily.shift(5).rolling(20).mean()).to_numpy()
    return {'volume': active, 'trend': falling, 'both': active & falling}


class PeakFilter:
    def __init__(self, allow):
        self.allow = allow
        self.age = 0
        self.checked = False
        self.cap = None
        self.decisions = []

    def close(self, close, prior_peak, was_full, invested, peak):
        if not invested or not was_full or not peak or close > prior_peak:
            self.checked = False
            self.cap = None
        if not was_full or not invested or not peak or close >= peak:
            self.age = 0
        else:
            self.age += 1
        self.ready = self.age >= 10 and close <= peak * .875
        return invested, peak

    def orders(self, i, planned, shares, cash, quote):
        if not self.checked and self.ready and shares[0] >= 200:
            self.checked = True
            self.decisions.append(i)
            if self.allow[i]:
                self.cap = shares[0] - 100 * int(shares[0] // 200)
        if self.cap is not None:
            planned[0] = min(planned[0], self.cap - shares[0])
        return planned

    def buy(self, price):
        pass
