# -*- coding: utf-8 -*-
"""Daily diagnostic.

python -m Stragety.RedisQMT.A144.research.compression_breakout --output output/analysis/compression_breakout_20261125

Look for breakout from a contracting range within the historical CSI500
main-board pool. Require a new 20-day closing breakout above recent highs,
positive 60-day trend and a surge in turnover. Compare with the identical
breakout without the compression condition. Hold at most three sleeves.
Exit below MA20, on a two-ATR close-based trail or at ten sessions.
See CompressionBreakout_v18_20261125.md for validation boundaries.
"""


def features(frame):
    close = frame.close
    previous = close.shift()
    true_range = (frame.high - frame.low).combine((frame.high - previous).abs(), max)
    true_range = true_range.combine((frame.low - previous).abs(), max)
    atr = true_range.rolling(20, min_periods=20).mean()
    typical_turnover = frame.amount.rolling(20, min_periods=20).mean().shift()
    ma20 = close.rolling(20, min_periods=20).mean()
    momentum = close.pct_change(60, fill_method=None)
    compressed = true_range.rolling(5, min_periods=5).mean().shift() <= .8 * atr.shift()
    breakout = ((close > frame.high.rolling(20, min_periods=20).max().shift())
                & (close > ma20) & (momentum > 0) & (typical_turnover >= 3e7)
                & (frame.amount >= typical_turnover * 1.3) & (frame.volume > 0))
    return frame.assign(ma20=ma20, atr=atr, momentum=momentum,
                        compressed=compressed, breakout=breakout)
