# -*- coding: utf-8 -*-
# 检查 python -m pytest tests/test_dayt_0647.py -q
# 离线回放 python -m backtest.dayt_0647 core （准备见 DayT_v0650_CoreLotDayT.md）
# 无实盘入口。保留100股，昨收距60日最低收盘涨50%且不低于MA20时恢复200股。
# 跌破MA20且回撤3ATR降至100股，满仓时前高突破失败反T一手，回落0.5ATR或14:45补回。

from Stragety.MiniQMT_Stragety.core.dayt_inventory import InventoryOrders


class CoreLot(InventoryOrders):
    def __init__(self, enable_t=True):
        super().__init__(enable_t)
        self.target = 100

    def prepare(self, history):
        self.prepare_recovery(history, floor=100)
