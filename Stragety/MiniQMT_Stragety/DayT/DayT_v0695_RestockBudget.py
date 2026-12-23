# 离线检查 python -m backtest.fiber_restock_budget，无实盘入口。详见 DayT_v0695_RestockBudget.md。
# 80 日涨 80% 后峰值回撤 17.5% 退出，突破旧峰或深跌 47.5% 且达 MA6 恢复。
# 回补满 60 日未跟踪且跌破买价限 200 股，股或指数站上走高 MA20 放至 300，两者确认解限。
# 09:35 保护减仓按 10% 反弹压力保留回补现金，次分钟撮合。周期清仓不拦截。


def affordable_sale(requested, sold, cash, quote, anchor, rebound):
    """Return largest sale in lots covering the cumulative outstanding quantity."""
    sell_price = round(quote * .997, 2)
    buy_price = round(max(anchor, quote) * (1 + rebound) * 1.003, 2)
    for qty in range(int(requested), 0, -100):
        gross = qty * sell_price
        proceeds = gross - max(5., gross * .00025) - gross * .00051
        # Match the engine's conservative buy sizing, including the 5 yuan buffer.
        needed = (sold + qty) * buy_price * 1.00026 + 5.
        if cash + proceeds >= needed:
            return qty
    return 0


class RestockBudget:
    def __init__(self, rebound):
        self.rebound = rebound
        self.original = None

    def apply(self, limited, planned, shares, cash, quote):
        if not limited:
            self.original = None
            return planned
        if self.original is None:
            self.original = shares
            self.anchor = quote
        if planned >= 0 or self.rebound is None:
            return planned
        if self.rebound == 0:
            return 0
        sold = max(0, self.original - shares)
        return -affordable_sale(-planned, sold, cash, quote, self.anchor, self.rebound)
