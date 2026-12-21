"""Shared lot sizing, buyback and intraday sell rules for offline DayT policies."""
from Stragety.MiniQMT_Stragety.core.dayt_net_risk import FeeEstimate


class InventoryOrders:
    def __init__(self, enable_t=True):
        self.enable_t = enable_t
        self.target = 0

    def reset_session(self):
        self.sale = None
        self.peak = 0
        self.attempted = False

    def sell_signal(self, price, opening):
        return self.peak >= self.high + .2 * self.atr and opening < price < self.high

    def decide(self, minute, price, opening, shares, available, cash):
        self.peak = max(self.peak, price)
        if minute < 935 or minute >= 1456 or 1130 <= minute <= 1300:
            return 0
        if shares > self.target:
            return -(min(available, shares - self.target) // 100 * 100)
        if shares < self.target:
            if self.sale and minute < 1445 and price > self.sale - .5 * self.atr:
                return 0
            limit = round(price * 1.003, 2)
            lots = int(max(0, cash - 5) / (limit * 1.001 * 100))
            return min(lots, (self.target - shares) // 100) * 100
        if (self.enable_t and not self.attempted and available >= 100 and shares == 200
                and minute < 1400 and self.sell_signal(price, opening)):
            cost = FeeEstimate().round_trip(price, price, 100, 'SELL')
            if cash >= 100 * self.atr + cost and .5 * self.atr * 100 >= 2 * cost:
                self.attempted = True
                return -100
        return 0

    def prepare_recovery(self, history, floor):
        prices = history.tail(60)
        if len(prices) != 60 or not prices.index.is_monotonic_increasing or not prices.index.is_unique:
            raise ValueError('expected 60 ordered completed sessions')
        close = prices.close
        prior = close.shift()
        tr = prices.high.clip(lower=prior) - prices.low.clip(upper=prior)
        self.atr = float(tr.tail(14).mean())
        self.high = float(prices.high.tail(20).max())
        ma20 = close.tail(20).mean()
        if close.iloc[-1] >= ma20 and close.iloc[-1] >= 1.5 * close.min():
            self.target = 200
        elif close.iloc[-1] < ma20 and self.high - close.iloc[-1] >= 3 * self.atr:
            self.target = floor
        self.reset_session()
