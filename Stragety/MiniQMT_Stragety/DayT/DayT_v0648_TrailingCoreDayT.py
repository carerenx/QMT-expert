# -*- coding: utf-8 -*-
# 检查 python -m pytest tests/test_dayt_0647.py -q
# 离线回测 python -m backtest.dayt_0647 trailing （准备见 DayT_v0648_TrailingCoreDayT.md）
# 无实盘入口。MA20>MA60 且收盘突破前20日最高收盘时入场，距20日高点3ATR且破MA20退出。
# 盘中从高点回撤1ATR且跌破开盘时反T一手，回落0.5ATR或14:45尝试买回。

from Stragety.MiniQMT_Stragety.core.dayt_inventory import InventoryOrders


class TrailingCore(InventoryOrders):
    def __init__(self, enable_t=True):
        super().__init__(enable_t)
        self.target = None

    def sell_signal(self, price, opening):
        return self.peak - price >= self.atr and price < opening

    def prepare(self, history):
        if len(history) < 60 or not history.index.is_monotonic_increasing or not history.index.is_unique:
            raise ValueError('expected 60 ordered completed bars')
        close = history.close
        prior = close.shift()
        tr = history.high.clip(lower=prior) - history.low.clip(upper=prior)
        self.atr = float(tr.tail(14).mean())
        ma20 = close.tail(20).mean()
        rising = ma20 > close.tail(60).mean()
        if self.target is None:
            self.target = 200 if rising and close.iloc[-1] >= ma20 else 0
        if rising and close.iloc[-1] > close.iloc[-21:-1].max():
            self.target = 200
        elif close.iloc[-1] < ma20 and history.high.tail(20).max() - close.iloc[-1] >= 3 * self.atr:
            self.target = 0
        self.reset_session()
