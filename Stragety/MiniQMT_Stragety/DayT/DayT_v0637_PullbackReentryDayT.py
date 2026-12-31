"""Offline DayT pullback reentry on a rising daily MA60.

Replay: python -m backtest.dayt_pullback_validation
Wait for a 1 or 1.5 daily-volatility pullback from a five-session high, then
buy the next session after a higher close. The signal lasts up to five
sessions and ends early if the rising MA60 trend fails. No live entry point.
See DayT_v0637_PullbackReentryDayT.md.
"""

import pandas as pd


def pullback_exposure(close, multiplier):
    prior = close.shift()
    average = prior.rolling(60).mean()
    trend = (prior > average) & (average > average.shift(20))
    high = prior.rolling(5).max()
    volatility = prior.pct_change().rolling(20).std()
    entry = trend & (prior > prior.shift()) & ((high - prior) >= multiplier * high * volatility)
    targets = []
    remaining = 0
    for rising, candidate in zip(trend, entry):
        if remaining and rising:
            remaining -= 1
            targets.append(True)
        elif remaining or (targets and targets[-1]):
            remaining = 0
            targets.append(False)
        elif candidate:
            remaining = 4
            targets.append(True)
        else:
            targets.append(False)
    return pd.Series(targets, index=close.index)
