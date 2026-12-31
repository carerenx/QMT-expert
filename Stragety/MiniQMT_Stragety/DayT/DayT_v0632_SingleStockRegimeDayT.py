"""Offline single-stock strategy for Changfei Optical Fibre (601869.SH).

Replay: python -m backtest.dayt_single_stock_regime --output output/analysis/dayt_601869_v0632/base
Enter up to two lots after two closes above prior MA20 and prior close. A
strong MA20/MA60 trend suspends the one-lot reverse T and follows a 4 ATR stop.
After price reaches 6x entry, reduce at 1 ATR and exit at 2.5 ATR of pullback.
Offline only. See DayT_v0632_SingleStockRegimeDayT.md.
"""

from dataclasses import dataclass


SYMBOL = '601869.SH'
LOT = 100
TARGET_SHARES = 200


@dataclass
class RegimePolicy:
    maturity_multiple: float = 6.0
    trim_atr: float = 1.0
    exit_atr: float = 2.5
    entry: float = 0.0
    peak: float = 0.0
    trend_peak: float = 0.0
    broad_stop: float = 0.0
    trim_stop: float = 0.0
    exit_stop: float = 0.0
    session_peak: float = 0.0
    trend_started: bool = False
    mature: bool = False
    trim_due: bool = False
    trimmed: bool = False
    exit_due: bool = False
    exited: bool = False
    t_sell_price: float = 0.0
    t_sell_atr: float = 0.0
    t_used: bool = False
    entry_hits: int = 0

    def reset_day(self, dividend=0.0):
        self.session_peak = 0.0
        self.t_used = bool(self.t_sell_price)
        self.entry_hits = 0
        if dividend:
            for field in ('entry', 'peak', 'trend_peak', 'broad_stop', 'trim_stop', 'exit_stop', 't_sell_price'):
                value = getattr(self, field)
                if value:
                    setattr(self, field, max(0.0, value - dividend))

    def on_fill(self, label, price, remaining):
        if label == 'ENTRY':
            self.entry = self.peak = price
            self.trend_peak = 0.0
            self.broad_stop = self.trim_stop = self.exit_stop = 0.0
            self.trend_started = self.mature = self.trim_due = self.trimmed = self.exit_due = False
        elif label == 'T-SELL':
            self.t_sell_price = price
            self.t_used = True
        elif label == 'T-BUY':
            self.t_sell_price = self.t_sell_atr = 0.0
        elif label == 'TRIM':
            self.trim_due = False
            self.trimmed = True
        elif label == 'EXIT' and remaining == 0:
            self.exited = True
            self.entry = self.t_sell_price = self.t_sell_atr = 0.0
            self.entry_hits = 0
            self.exit_due = self.trim_due = False

    def action(self, price, clock, shares, sellable, day, enable_t=True):
        self.session_peak = max(self.session_peak, price)
        if not self.entry:
            level = day['high60'] if self.exited else day['ma20']
            eligible = (price > level and (day['strong'] if self.exited else price > day['previous_close']))
            self.entry_hits = self.entry_hits + 1 if eligible else 0
            return ('ENTRY', TARGET_SHARES) if self.entry_hits >= 2 else ('', 0)

        atr = day['atr']
        self.peak = max(self.peak, price)
        self.trend_started = self.trend_started or day['strong']
        if self.trend_started:
            self.trend_peak = max(self.trend_peak, price)
            self.broad_stop = max(self.broad_stop, self.trend_peak - 4 * atr)
        self.mature = self.mature or self.peak >= self.entry * self.maturity_multiple
        if self.mature:
            self.trim_stop = max(self.trim_stop, self.peak - self.trim_atr * atr)
            self.exit_stop = max(self.exit_stop, self.peak - self.exit_atr * atr)
            self.trim_due = self.trim_due or (not self.trimmed and price <= self.trim_stop)
        stop = max(self.broad_stop, self.exit_stop) if self.trend_started else self.entry - 4 * atr
        self.exit_due = self.exit_due or price <= stop
        if self.exit_due:
            return 'EXIT', -(min(shares, sellable) // LOT * LOT)
        if self.t_sell_price:
            close_t = (price <= self.t_sell_price - .5 * self.t_sell_atr
                       or price >= self.t_sell_price + .5 * self.t_sell_atr
                       or clock >= '144500' or self.mature or day['strong'])
            return ('T-BUY', LOT) if close_t else ('', 0)
        if self.trim_due and shares >= 2 * LOT:
            return 'TRIM', -LOT if sellable >= LOT else 0
        if (enable_t and not self.mature and not self.trimmed and not self.t_used
                and not self.trend_started and day['range'] and shares >= 2 * LOT and sellable >= LOT
                and '094000' <= clock <= '140000' and self.session_peak >= day['open'] + .65 * atr
                and self.session_peak - price >= .35 * atr and price >= day['open']):
            self.t_sell_atr = atr
            return 'T-SELL', -LOT
        return '', 0
