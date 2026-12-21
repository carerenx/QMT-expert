# 离线检查 python -m backtest.fiber_exit_cash，无实盘入口。详见 DayT_v0687_ExitCash.md。
# 依托周期目标，80 日上涨 80% 后回撤 17.5% 退出，突破旧峰或深跌 47.5% 且达到 MA6 恢复。
# 仅指定阶段允许现金买足整手，其他阶段买入后最多 200 股，不额外卖出。
# locked 组首次恢复前按首日 09:35 可负担股数封顶，未成交额度可重试。


class ExitCash:
    def __init__(self, allowed):
        self.allowed = allowed
        self.phase = 'initial'
        self.restored = None
        self.initial_limit = None

    def close(self, close, prior_peak, was_full, invested, peak):
        self.restored = None
        if not was_full and invested:
            self.restored = 'breakout' if close > prior_peak else 'deep'
        return invested, peak

    def orders(self, i, planned, shares, cash, quote):
        # Morning inventory reflects fills through yesterday, including partial exits.
        if shares[0] == 0 and self.restored:
            self.phase = self.restored
        if self.initial_limit is None:
            self.initial_limit = shares[0] + max(0, planned[0])
        if planned[0] > 0 and self.phase not in self.allowed:
            locked = self.phase == 'initial' and 'locked' in self.allowed
            limit = self.initial_limit if locked else 200
            planned[0] = min(planned[0], max(0, limit - shares[0]))
        return planned

    def buy(self, price):
        pass
