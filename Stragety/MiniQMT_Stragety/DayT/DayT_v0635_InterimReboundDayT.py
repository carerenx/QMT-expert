"""Offline single-stock strategy for Changfei Optical Fibre (601869.SH).

Replay: python -m backtest.dayt_single_stock_regime --interim --output output/analysis/dayt_601869_v0635/base
Enter above prior MA20 and close. Trade one reverse-T lot on a 0.5 ATR run-up.
Stage the primary exit after a 6x rise. While waiting for the 50% drawdown
and three-session breakout, trade 0.35 ATR rebound entries with 0.35/0.75
ATR take/stop. After the recovery exit, use the afternoon rebound rules.
Offline only. See DayT_v0635_InterimReboundDayT.md.
"""

from dataclasses import dataclass


SYMBOL = '601869.SH'
LOT = 100
TARGET_SHARES = 200
RECOVERY_DRAWDOWN = .50
RECOVERY_RECLAIM = .60
RECOVERY_EXIT_ATR = 1.5
T_RUN_ATR = .50
T_PULLBACK_ATR = .15
T_DISCOUNT_ATR = .20
T_STOP_ATR = .50
BOUNCE_SHOCK_ATR = .30
BOUNCE_RETRACE_ATR = .35
BOUNCE_TARGET_ATR = 1.0
BOUNCE_STOP_ATR = .35
INTERIM_SHOCK_ATR = .35
INTERIM_RETRACE_ATR = .35
INTERIM_TARGET_ATR = .35
INTERIM_STOP_ATR = .75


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
    session_first: float = 0.0
    session_low: float = float('inf')
    trend_started: bool = False
    mature: bool = False
    trim_due: bool = False
    trimmed: bool = False
    exit_due: bool = False
    exited: bool = False
    t_sell_price: float = 0.0
    t_used: bool = False
    entry_hits: int = 0
    recovery_anchor: float = 0.0
    recovery_low: float = 0.0
    recovery_enabled: bool = False
    recovery_active: bool = False
    recovery_used: bool = False
    recovery_mature: bool = False
    bounce_enabled: bool = False
    bounce_active: bool = False
    bounce_sold_today: bool = False
    interim_active: bool = False

    def reset_day(self, dividend=0.0):
        self.session_peak = 0.0
        self.session_first = 0.0
        self.session_low = float('inf')
        self.bounce_sold_today = False
        self.t_used = bool(self.t_sell_price)
        self.entry_hits = 0
        if dividend:
            for field in ('entry', 'peak', 'trend_peak', 'broad_stop', 'trim_stop', 'exit_stop',
                          't_sell_price', 'recovery_anchor', 'recovery_low'):
                value = getattr(self, field)
                if value:
                    setattr(self, field, max(0.0, value - dividend))

    def on_fill(self, label, price, remaining):
        if label in ('ENTRY', 'RECOVERY-ENTRY', 'BOUNCE-ENTRY', 'INTERIM-ENTRY'):
            self.entry = self.peak = price
            self.trend_peak = 0.0
            self.broad_stop = self.trim_stop = self.exit_stop = 0.0
            self.trend_started = self.mature = self.trim_due = self.trimmed = self.exit_due = False
            self.recovery_active = label == 'RECOVERY-ENTRY'
            self.bounce_active = label == 'BOUNCE-ENTRY'
            self.interim_active = label == 'INTERIM-ENTRY'
            if self.recovery_active:
                self.recovery_used = True
        elif label == 'T-SELL':
            self.t_sell_price = price
            self.t_used = True
        elif label == 'T-BUY':
            self.t_sell_price = 0.0
        elif label == 'TRIM':
            self.trim_due = False
            self.trimmed = True
        elif label in ('EXIT', 'RECOVERY-EXIT', 'BOUNCE-EXIT', 'INTERIM-EXIT') and remaining == 0:
            if label == 'EXIT' and self.mature and not self.recovery_used:
                self.recovery_anchor = self.peak
                self.recovery_low = price
                self.recovery_enabled = False
            self.exited = True
            if label == 'RECOVERY-EXIT':
                self.bounce_enabled = True
            self.bounce_sold_today = label in ('BOUNCE-EXIT', 'INTERIM-EXIT')
            self.bounce_active = False
            self.interim_active = False
            self.recovery_active = False
            self.entry = self.t_sell_price = 0.0
            self.entry_hits = 0
            self.exit_due = self.trim_due = False

    def action(self, price, clock, shares, sellable, day, enable_t=True):
        self.session_first = self.session_first or price
        self.session_low = min(self.session_low, price)
        self.session_peak = max(self.session_peak, price)
        atr = day['atr']
        waiting = self.recovery_anchor and not self.recovery_used
        if waiting:
            self.recovery_low = min(self.recovery_low, price)
            if not self.recovery_enabled and self.recovery_low <= (1 - RECOVERY_DRAWDOWN) * self.recovery_anchor:
                self.recovery_enabled = True
                self.entry_hits = 0
        if not self.entry:
            if self.bounce_enabled:
                if (not self.bounce_sold_today and '130000' <= clock <= '144500'
                        and self.session_first - self.session_low >= BOUNCE_SHOCK_ATR * atr
                        and price - self.session_low >= BOUNCE_RETRACE_ATR * atr):
                    return 'BOUNCE-ENTRY', LOT
                return '', 0
            if waiting:
                if self.recovery_enabled and price > day['high3']:
                    self.entry_hits += 1
                    return ('RECOVERY-ENTRY', LOT) if self.entry_hits >= 2 else ('', 0)
                if self.recovery_enabled:
                    self.entry_hits = 0
                if (not self.bounce_sold_today and '100000' <= clock <= '143000'
                        and self.session_first - self.session_low >= INTERIM_SHOCK_ATR * atr
                        and price - self.session_low >= INTERIM_RETRACE_ATR * atr):
                    return 'INTERIM-ENTRY', LOT
                if self.recovery_enabled:
                    return '', 0
            level = day['high60'] if self.exited else day['ma20']
            eligible = (price > level and (day['strong'] if self.exited else price > day['previous_close']))
            self.entry_hits = self.entry_hits + 1 if eligible else 0
            return ('ENTRY', TARGET_SHARES) if self.entry_hits >= 2 else ('', 0)

        self.peak = max(self.peak, price)
        if self.bounce_active or self.interim_active:
            target = INTERIM_TARGET_ATR if self.interim_active else BOUNCE_TARGET_ATR
            stop = INTERIM_STOP_ATR if self.interim_active else BOUNCE_STOP_ATR
            if sellable >= LOT:
                self.exit_due = self.exit_due or price >= self.entry + target * atr or price <= self.entry - stop * atr
            label = 'INTERIM-EXIT' if self.interim_active else 'BOUNCE-EXIT'
            return (label, -sellable) if self.exit_due else ('', 0)
        if self.recovery_active:
            reclaim = self.recovery_low + RECOVERY_RECLAIM * (self.recovery_anchor - self.recovery_low)
            self.recovery_mature = self.recovery_mature or self.peak >= reclaim
            multiple = RECOVERY_EXIT_ATR if self.recovery_mature else 4
            self.exit_stop = max(self.exit_stop, self.peak - multiple * atr)
            self.exit_due = self.exit_due or price <= self.exit_stop
            if self.exit_due:
                return 'RECOVERY-EXIT', -(min(shares, sellable) // LOT * LOT)
            return self.trade_t(price, clock, shares, sellable, atr, enable_t)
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
        if self.trim_due and shares >= 2 * LOT:
            return 'TRIM', -LOT if sellable >= LOT else 0
        return self.trade_t(price, clock, shares, sellable, atr, enable_t and not self.trimmed)

    def trade_t(self, price, clock, shares, sellable, atr, can_sell):
        if self.t_sell_price:
            close_t = (price <= self.t_sell_price - T_DISCOUNT_ATR * atr
                       or price >= self.t_sell_price + T_STOP_ATR * atr or clock >= '144500')
            return ('T-BUY', LOT) if close_t else ('', 0)
        if (can_sell and not self.t_used and shares >= 2 * LOT and sellable >= LOT
                and '094000' <= clock <= '140000' and self.session_peak >= self.session_first + T_RUN_ATR * atr
                and self.session_peak - price >= T_PULLBACK_ATR * atr
                and price >= self.session_first + .15 * atr):
            return 'T-SELL', -LOT
        return '', 0
