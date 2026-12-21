# -*- coding: utf-8 -*-
# 检查 python -m pytest tests/test_dayt_0647.py -q
# 离线回放 python -m backtest.dayt_0647 strong （准备见 DayT_v0649_StrongRecoveryDayT.md）
# 无实盘入口。昨收高于60日最低收盘50%且在MA20上方时恢复200股，破MA20且回撤3ATR清仓。
# 反T仅在失守前高后卖一手，回落0.5ATR或14:45补回，目标价差至少两倍估计成本。

from Stragety.MiniQMT_Stragety.core.dayt_inventory import InventoryOrders


class StrongRecovery(InventoryOrders):
    def prepare(self, history):
        self.prepare_recovery(history, floor=0)
