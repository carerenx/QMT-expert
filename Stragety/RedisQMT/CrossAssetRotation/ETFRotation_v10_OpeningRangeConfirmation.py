# -*- coding: utf-8 -*-
"""Offline study.

python -m Stragety.RedisQMT.CrossAssetRotation.research.peer_breadth --opening-range --output output/analysis/opening_range_20261125

Apply to the fixed weekly positive-momentum ETF selection in the research
runner. Size at 09:45 as in the control and confirm incremental buys when a
later completed minute closes above the 09:31–09:45 high. The first possible
execution is the following minute open. The buy window ends at 10:00.
Exits and reductions follow the normal schedule.
See OpeningRange_v10_20261125.md for scope and results.
"""


def confirmed_execution(high, close, volume, tradable, first_execution, end_execution):
    """Find the first eligible execution index using completed minutes only."""
    if not all(tradable[:first_execution]) or sum(volume[:first_execution]) <= 0:
        return None
    barrier = max(high[:first_execution])
    for signal in range(first_execution, end_execution - 1):
        if tradable[signal] and volume[signal] > 0 and close[signal] > barrier:
            return signal + 1
    return None
