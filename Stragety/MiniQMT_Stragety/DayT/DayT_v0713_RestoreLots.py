# 离线检查 python -m pytest -q tests/test_fiber_restore_lots.py
# 离线回测 python -m backtest.fiber_restore_lots，无实盘入口。详见 DayT_v0713_RestoreLots.md。
# 80 日低收盘上涨 80% 后跟踪峰值，回落 17.5% 清仓，突破或跌 47.5% 且达到 MA6 恢复。
# 实际清空后首笔买入须能负担清仓前股数，成交后或本轮持仓信号结束解除。次日 09:35 限价 ±0.3%，09:36 撮合。


class RestoreLots:
    def __init__(self):
        self.inventory = 0
        self.invested = True

    def close(self, close, prior_peak, was_full, invested, peak):
        if was_full and not invested:
            self.inventory = 0
        self.invested = invested
        return invested, peak

    def orders(self, i, planned, shares, cash, quote):
        if not self.invested:
            self.inventory = max(self.inventory, int(shares[0]))
        elif shares[0] > 0:
            self.inventory = 0
        elif planned[0] < self.inventory:
            planned[0] = 0
        return planned

    def buy(self, price):
        self.inventory = 0
