# 离线检查 python -m pytest -q tests/test_fiber_peak_age.py
# 离线回测 python -m backtest.fiber_peak_age，无实盘入口。详见 DayT_v0705_PeakAge.md。
# 80 日涨 80% 跟踪最高收盘，回撤 17.5% 退出。连续 10 个收盘未触及峰值后收紧至 12.5%。
# 空仓后突破旧峰或深跌 47.5% 且达到 MA6 恢复。次日 09:35 限价 ±0.3%，次分钟撮合。
# 追加对照在提前退出信号后暂停收紧 60 或 120 日，原 17.5% 退出不受影响。


class PeakAge:
    def __init__(self, wait=10, stop=.125, cooldown=0):
        self.wait = wait
        self.stop = stop
        self.cooldown = cooldown
        self.age = 0
        self.offset = -1
        self.signals = []

    def close(self, close, prior_peak, was_full, invested, peak):
        self.offset += 1
        if not was_full or not invested or not peak or close >= peak:
            self.age = 0
        else:
            self.age += 1
            ready = not self.signals or self.offset - self.signals[-1][0] > self.cooldown
            if ready and self.age >= self.wait and close <= peak * (1 - self.stop):
                self.signals.append((self.offset, self.age, 1 - close / peak))
                return False, peak
        return invested, peak

    def buy(self, price):
        # Execution prices do not change a completed-close peak.
        pass
