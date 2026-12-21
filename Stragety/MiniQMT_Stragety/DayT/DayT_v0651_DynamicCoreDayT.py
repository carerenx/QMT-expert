# -*- coding: utf-8 -*-
# 检查 python -m pytest tests/test_dayt_0647.py -q
# 离线回放 python -m backtest.dayt_0647 dynamic （准备见 DayT_v0651_DynamicCoreDayT.md）
# 无实盘入口。MA50较10日前下降且昨收跌破时清仓，二者转强恢复一手。
# 距60日最低收盘上涨50%且不低于MA20加至两手，破MA20回撤3ATR减一手。
# 满仓突破前高失败反T一手，回落0.5ATR或14:45补回。

from Stragety.MiniQMT_Stragety.core.dayt_inventory import InventoryOrders


class DynamicCore(InventoryOrders):
    def __init__(self, enable_t=True):
        super().__init__(enable_t)
        self.target = 100

    def prepare(self, history):
        self.prepare_recovery(history, floor=min(self.target, 100))
        close = history.close.tail(60)
        ma50 = close.tail(50).mean()
        previous = close.head(50).mean()
        if close.iloc[-1] < ma50 < previous:
            self.target = 0
        elif close.iloc[-1] > ma50 > previous:
            self.target = max(self.target, 100)
