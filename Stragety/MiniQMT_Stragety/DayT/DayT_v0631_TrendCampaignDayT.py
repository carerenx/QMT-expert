"""Offline v0631 trend overlay for an already-held DayT position.

Replay: python -m backtest.replay_v0628_qmt --data analysis/dayt_v0628_qmt_1m_20261125 --strategy Stragety/MiniQMT_Stragety/DayT/DayT_v0630_StrongTrendCoreDayT.py --output output/analysis/dayt_601869_v0631/base --t-only-symbol 601869.SH --initial-shares 200 --initial-cash 2141.58 --trend-campaign-atr 4
Strong trend: prior close > MA60 and MA20 >= 1.10 * MA60. Suspend DayT once
existing legs are closed. Exit through a ratcheting peak minus four ATR14
stop. Cash may reenter on a new 60-session high under the same trend filter.
No live entry point. See DayT_v0631_TrendCampaignDayT.md.
"""

from dataclasses import dataclass

import pandas as pd


@dataclass
class TrendCampaign:
    atr_multiple: float = 4.0
    phase: str = 'dayt'
    peak: float = 0.0
    stop: float = 0.0
    atr: float = 0.0
    breakout: float = 0.0
    strong: bool = False
    pending_order: int | None = None

    def prepare_day(self, completed, action):
        close = completed.close
        if len(close) < 60:
            raise ValueError('Trend campaign requires 60 completed daily bars')
        ma60 = close.tail(60).mean()
        self.strong = bool(close.iloc[-1] > ma60 and close.tail(20).mean() >= 1.10 * ma60)
        tr = pd.concat([completed.high - completed.low, (completed.high - close.shift()).abs(),
                        (completed.low - close.shift()).abs()], axis=1).max(axis=1)
        self.atr = float(tr.tail(14).mean())
        self.breakout = float(close.tail(60).max())
        if action and self.phase == 'trend':
            adjustment = 1 + float(action.get('stockBonus', 0)) + float(action.get('stockGift', 0))
            dividend = float(action.get('interest', 0))
            self.peak = (self.peak - dividend) / adjustment
            self.stop = (self.stop - dividend) / adjustment

    def observe(self, price, shares, open_legs):
        if self.phase == 'dayt':
            if not self.strong or not shares or open_legs:
                return
            self.phase = 'trend'
        if self.phase == 'trend':
            self.peak = max(self.peak, price)
            self.stop = max(self.stop, self.peak - self.atr_multiple * self.atr)
            if price <= self.stop:
                self.phase = 'exit'
        elif self.phase == 'exit' and not shares:
            self.phase = 'cash'
        elif self.phase == 'cash' and self.strong and price > self.breakout:
            self.phase = 'entry'
        elif self.phase == 'entry' and shares:
            # Keep a partial reentry as the next actual trend position.
            self.phase = 'trend'
            self.peak = self.stop = 0.0
