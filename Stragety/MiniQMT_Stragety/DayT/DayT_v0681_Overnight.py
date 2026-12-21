# -*- coding: utf-8 -*-
# 检查 python -m pytest tests/test_v0628_qmt_replay.py -q
# 离线回放 python -m backtest.fiber_lastlot overnight，详见 DayT_v0681_Overnight.md，无实盘入口
# 反T新卖保留一手，跨日仍缺仓则暂停做T。每天09:35按原卖价回落1%或无条件尝试，
# 限价上浮0.3%，回落模式另受卖价99%限制。最多恢复200股，成交次日恢复做T。


class Overnight:
    def __init__(self, mode):
        self.mode = mode
        self.sale = None
        self.pending = None
        self.days = 0

    def prepare(self, shares, fills):
        if shares>=200:
            self.sale = None
        elif self.sale is None:
            self.sale = next(f['price'] for f in reversed(fills) if f['label']=='REV-T sell')
        if self.sale is not None:
            self.days += 1

    def limit(self, quote, cash):
        price = round(quote*1.003,2)
        if self.mode=='dip':
            ceiling = round(self.sale*.99,2)
            if quote>ceiling:
                return None
            price = min(price,ceiling)
        if cash>=price*100*1.00026+5:
            return price
