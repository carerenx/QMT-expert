# -*- coding: utf-8 -*-
"""Offline: python -m Stragety.RedisQMT.CrossAssetRotation.research.peer_breadth --concentrated-trend --output output/analysis/concentrated_trend_20261125

The research runner combines weekly momentum ranking and early-session breakout
confirmation with two independent changes: a single full-size cash sleeve, and
an MA10 exit for holdings in addition to the original MA20 exit. An exited
holding is excluded from replacement on that same session.
See ConcentratedTrend_v11_20261125.md for the experimental design.
"""


def fast_exit_targets(targets, holdings, history):
    """Use completed daily bars to exclude deteriorating incumbent positions."""
    weak = set()
    for code in holdings:
        closes = history[code].close
        if closes.iloc[-1] < closes.tail(10).mean():
            weak.add(code)
    return tuple(code for code in targets if code not in weak)
