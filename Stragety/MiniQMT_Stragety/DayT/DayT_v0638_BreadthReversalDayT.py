"""Offline DayT market-breadth reversal and stock confirmation.

Replay: python -m backtest.dayt_breadth_reversal_validation
After 5-session breadth dips to 30%, wait for 3-session breadth to cross
55%, then open a five-session window. Hold only above MA20 and at least
as strong as the reference group's median 20-session return.
See DayT_v0638_BreadthReversalDayT.md.
"""


def market_window(prices):
    long_returns = prices.pct_change(5, fill_method=None)
    short_returns = prices.pct_change(3, fill_method=None)
    slow = long_returns.gt(0).where(long_returns.notna()).mean(axis=1)
    fast = short_returns.gt(0).where(short_returns.notna()).mean(axis=1)
    event = ((slow.shift().rolling(3).min() <= .30) & (fast >= .55) & (fast.shift() < .55)).shift(fill_value=False)
    return event, event.rolling(5, min_periods=1).max().astype(bool)


def confirmed_window(close, window, benchmark_momentum):
    prior = close.shift()
    return window & (prior > prior.rolling(20).mean()) & (prior.pct_change(20) >= benchmark_momentum)
