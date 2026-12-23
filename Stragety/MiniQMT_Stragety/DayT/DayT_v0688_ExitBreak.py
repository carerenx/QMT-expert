# 离线检查 python -m backtest.fiber_exit_break，无实盘入口。详见 DayT_v0688_ExitBreak.md。
# 周期涨幅达到 80% 后跟踪峰值，回撤 17.5% 时需跌破此前 20 日最低收盘才退出。
# 回撤 25% 直接发出退出信号。突破旧峰或深跌 47.5% 且达到 MA6 恢复。


class ExitBreak:
    def __init__(self, history, window):
        self.low = history.shift(1).rolling(window).min().to_numpy()[59:]
        self.index = 0
        self.deferred = 0

    def close(self, close, prior_peak, was_full, invested, peak):
        low = self.low[self.index]
        self.index += 1
        if was_full and not invested and close >= low and close > prior_peak * .75:
            self.deferred += 1
            return True, prior_peak
        return invested, peak

    def buy(self, price):
        pass
