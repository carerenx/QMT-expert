"""Offline trend candidates based on completed daily prices.

Replay: python -m backtest.dayt_transfer_validation
Keep a long position above MA50, on a 5/50 cross, or after a 40-session
breakout until a 15-session breakdown. Signals use only the preceding
session and trade during the next morning. See DayT_v0636_TransferableTrendDayT.md.
"""

CANDIDATES = ('close_ma50', 'ma5_ma50', 'channel40_15')


def target_exposure(close, rule):
    """Return the position to target on the date indexed by each result."""
    prior = close.shift()
    if rule == 'close_ma50':
        return prior > prior.rolling(50).mean()
    if rule == 'ma5_ma50':
        return prior.rolling(5).mean() > prior.rolling(50).mean()
    if rule == 'channel40_15':
        result = prior.copy() * float('nan')
        earlier = prior.shift()
        result.loc[prior > earlier.rolling(40).max()] = 1.
        result.loc[prior < earlier.rolling(15).min()] = 0.
        return result.ffill().fillna(0).astype(bool)
    raise ValueError(rule)


def filtered_exposure(close, market_breadth, median_momentum):
    return (target_exposure(close, 'close_ma50') & (market_breadth >= .55)
            & (close.pct_change(20).shift() >= median_momentum + .02))
