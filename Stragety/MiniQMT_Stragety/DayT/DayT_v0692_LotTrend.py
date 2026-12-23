# 离线检查 python -m backtest.fiber_lot_trend，无实盘入口。详见 DayT_v0692_LotTrend.md。
# 80 日涨 80% 后回撤 17.5% 退出，突破旧峰或深跌 47.5% 且达 MA6 恢复。
# 开户及清仓后首次恢复日锁定 09:35 购买力，至少允许恢复 200 股。
# 超额买入要求昨收与 MA20 均高于 MA60。对照检查全部扩仓或不许超额，均不强卖。
# 追加反向检验仅在上述条件未同时满足时买入超额股数。


class LotTrend:
    def __init__(self, mode, strong):
        self.mode = mode
        self.strong = strong
        self.limit = None
        self.recover = False
        self.source = 'initial'
        self.quotas = {}

    def close(self, close, prior_peak, was_full, invested, peak):
        self.recover = not was_full and invested
        return invested, peak

    def buy(self, price):
        pass

    def orders(self, i, planned, shares, cash, quote):
        if self.limit is None or (self.recover and shares[0] == 0):
            if self.recover:
                self.source = 'recovery'
            self.limit = max(200, shares[0]+max(0, planned[0]))
        if planned[0] <= 0:
            return planned
        if self.mode == 'base':
            self.quotas[i] = (self.source, self.limit)
            return planned
        allow = not self.strong[i] if self.mode == 'reverse' else self.strong[i]
        if self.mode == 'locked' or not allow:
            ceiling = 200 if self.mode == 'all' else self.limit
            planned[0] = min(planned[0], max(0, ceiling-shares[0]))
        return planned
