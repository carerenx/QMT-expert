# 离线检查 python -m pytest -q tests/test_fiber_second_buy.py
# 离线运行 python -m backtest.fiber_second_buy，无实盘入口。详见 DayT_v0699_SecondBuy.md。
# 80 日涨 80% 后回撤 17.5% 退出，突破旧峰或深跌 47.5% 且达到 MA6 恢复。
# 空仓再入买一半整手（向上取整）。相对首笔成交涨 5%、跌 10% 后从低收盘反弹 3%
# 或满 20 个交易日解除买入上限。昨收判断，09:35 限价，次分钟撮合，原退出优先。


class SecondBuy:
    def __init__(self, wait=20, mode='both', kind='all'):
        self.wait = wait
        self.mode = mode
        self.kind = kind
        self.events = []
        self.active = None

    def close(self, close, prior_peak, was_full, invested, peak):
        self.price = close
        self.entry = invested and not was_full
        self.reason = 'breakout' if close > prior_peak else 'deep'
        self.invested = invested
        return invested, peak

    def buy(self, price):
        if self.active is not None and self.active['fill'] is None:
            self.active['fill'] = self.day
            if self.single:
                self.active.update(release=self.day, reason='one_lot')
                self.active = None
                return
            self.cost = price
            self.low = price

    def orders(self, i, planned, shares, cash, quote):
        self.day = i
        if self.entry and shares[0] == 0 and self.kind in ('all', self.reason):
            self.active = dict(signal=i, kind=self.reason, fill=None, release=None, reason='open')
            self.events.append(self.active)
        event = self.active
        if event is None:
            return planned
        release = None
        if not self.invested:
            release = 'exit'
        elif event['fill'] is None:
            self.cap = ((int(planned[0]) // 100 + 1) // 2) * 100
            self.single = planned[0] == 100
        else:
            self.low = min(self.low, self.price)
            if self.mode in ('both', 'up') and self.price >= self.cost * 1.05:
                release = 'up'
            elif (self.mode in ('both', 'dip') and self.low <= self.cost * .90
                  and self.price >= self.low * 1.03):
                release = 'dip'
            elif i - event['fill'] >= self.wait:
                release = 'timeout'
        if release:
            event.update(release=i, reason=release)
            self.active = None
        else:
            planned[0] = min(planned[0], max(0, self.cap - shares[0]))
        return planned
