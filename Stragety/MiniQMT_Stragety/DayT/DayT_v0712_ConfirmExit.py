# 离线检查 python -m pytest -q tests/test_fiber_confirm_exit.py
# 离线回测 python -m backtest.fiber_confirm_exit，无实盘入口。详见 DayT_v0712_ConfirmExit.md。
# 80 日低收盘上涨 80% 后跟踪峰值，首次回落至少 17.5% 暂停买卖，连续两次达线清仓。
# 收复则取消等待，清仓后突破或跌 47.5% 且达到 MA6 再入。次日 09:35 限价 ±0.3%，09:36 撮合。


class ConfirmExit:
    def __init__(self):
        self.waiting = False

    def close(self, close, prior_peak, was_full, invested, peak):
        # The cycle engine has already applied the original 17.5% threshold.
        breach = was_full and not invested
        self.waiting = breach and not self.waiting
        return invested or self.waiting, peak

    def orders(self, i, planned, shares, cash, quote):
        if self.waiting:
            planned[0] = 0
        return planned

    def buy(self, price):
        pass
