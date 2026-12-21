# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_dayt_0646.py -q
# 离线回放 python -m backtest.dayt_0646 test （先按同名 Markdown 准备数据）
# 无实盘入口。昨收低于 MA20 且距20日高点超过3ATR退出，重上MA20恢复目标。
# 盘中涨0.8ATR回落0.15ATR卖一手，回落0.35ATR或尾盘补回。
# 默认预留一手1ATR加成本，目标价差至少两倍成本。详见 DayT_v0646_TrendInventoryDayT.md。


from Stragety.MiniQMT_Stragety.core.dayt_net_risk import FeeEstimate


class TrendInventory:
    def __init__(self, enable_t=True, guarded=True):
        self.enable_t = enable_t
        self.guarded = guarded
        self.target = 200

    def prepare(self, history):
        recent = history.tail(20)
        close = recent.close.iloc[-1]
        prior = history.close.shift().loc[recent.index]
        self.atr = (recent.high.clip(lower=prior) - recent.low.clip(upper=prior)).tail(14).mean()
        if close >= recent.close.mean():
            self.target = 200
        elif recent.high.max() - close > 3 * self.atr:
            self.target = 0
        self.peak = 0
        self.sale = None
        self.attempted = False

    def decide(self, minute, price, opening, shares, available, cash):
        self.peak = max(self.peak, price)
        if minute < 935 or minute >= 1456:
            return 0
        if shares > self.target:
            return -min(available, shares - self.target)
        if shares < self.target:
            if self.sale and minute < 1445 and price > self.sale - .35 * self.atr:
                return 0
            lots = int(max(0, cash - 5) / (round(price * 1.003, 2) * 1.001 * 100))
            return min(self.target - shares, lots * 100)
        if (self.enable_t and not self.attempted and available >= 100 and shares >= 200
                and minute < 1400 and self.atr > 0 and self.peak >= opening + .8 * self.atr
                and price <= self.peak - .15 * self.atr):
            if self.guarded:
                cost = FeeEstimate().round_trip(price, price, 100, 'SELL')
                if cash < 100 * self.atr + cost or .35 * self.atr * 100 < 2 * cost:
                    return 0
            self.attempted = True
            return -100
        return 0
