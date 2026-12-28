# 离线检查 python -m pytest -q tests/test_fiber_peak_trim.py
# 离线回测 python -m backtest.fiber_peak_trim，无实盘入口。详见 DayT_v0706_PeakTrim.md。
# 80 日低收盘上涨 80% 后跟踪峰值，连续 10 日低于峰值且回落 12.5% 时减半，卖出手数向下取整。
# 至少保留一手，突破旧峰解除上限。回撤 17.5% 清仓，突破或深跌 47.5% 且站上 MA6（含）再入。
# 次日 09:35 限价 ±0.3%，09:36 撮合。另测卖出向上取整和固定减一手。


class PeakTrim:
    def __init__(self, mode='half'):
        self.mode = mode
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
        return invested, peak

    def orders(self, i, planned, shares, cash, quote):
        if self.cap is None and self.ready and shares[0] >= 200:
            lots = int(shares[0] // 100)
            sold = (lots + int(self.mode == 'ceil')) // 2
            if self.mode == 'one':
                sold = 1
            self.cap = (lots - sold) * 100
        if self.cap is not None:
            planned[0] = min(planned[0], self.cap - shares[0])
        return planned

    def buy(self, price):
        # Only completed closes can release the cap.
        pass
