# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_dayt_0647.py -q
# 离线回放 python -m backtest.dayt_0647 compare （准备见 DayT_v0647_BreakoutDayT.md）
# 无实盘入口。昨收在 MA60 上且近10日创20日收盘新高时持200股，跌破MA20或回撤3ATR退出。
# 仅前高突破失败时反T一手，回落0.5ATR或14:45尝试补回，保留一手底仓。

from Stragety.MiniQMT_Stragety.core.dayt_inventory import InventoryOrders


class BreakoutInventory(InventoryOrders):
    def prepare(self, history):
        if len(history) < 60 or not history.index.is_monotonic_increasing or not history.index.is_unique:
            raise ValueError('expected 60 completed sessions in date order')
        close = history.close
        previous = close.shift()
        ranges = history.high.clip(lower=previous) - history.low.clip(upper=previous)
        self.atr = float(ranges.tail(14).mean())
        self.high = float(history.high.tail(20).max())
        breakout = close.tail(10).max() >= close.iloc[-30:-10].max()
        self.target = 0
        if (breakout and close.iloc[-1] >= close.tail(60).mean()
                and close.iloc[-1] >= close.tail(20).mean()
                and self.high - close.iloc[-1] < 3 * self.atr):
            self.target = 200
        self.reset_session()
