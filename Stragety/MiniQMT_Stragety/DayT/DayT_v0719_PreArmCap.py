# -*- coding: utf-8 -*-
# 离线检查 python -m pytest -q tests/test_fiber_prearm_cap.py
# 离线回放 python -m backtest.fiber_prearm_cap（详见 DayT_v0719_PreArmCap.md）
# 无实盘入口。80 日低收盘涨 80% 后跟踪峰值，回撤 17.5% 清仓，突破或跌 47.5% 站回 MA6 再入。
# 未激活且昨收低于 MA60 时，当日买入后持股不超过 200 股；只限新增买入，不卖出，激活后永久解除。
import numpy as np


class PreArmCap:
    def __init__(self, history, length=60, cap=200):
        self.cap = cap
        self.armed = False
        self.limit = None
        self.weak = (history.to_numpy()[59:] <
                     history.rolling(length).mean().to_numpy()[59:])
        self.i = 0

    def close(self, close, prior_peak, was_full, invested, peak):
        weak = bool(self.weak[self.i])
        self.i += 1
        # peak > 0 is observable evidence that tracking has been armed.
        if peak > 0:
            self.armed = True
        if self.armed:
            self.limit = None
        elif weak:
            self.limit = self.cap
        return invested, peak

    def orders(self, i, planned, shares, cash, quote):
        if self.limit is not None and planned[0] > 0:
            planned[0] = min(planned[0], max(0, self.limit - int(shares[0])))
        return planned

    def buy(self, price):
        pass
