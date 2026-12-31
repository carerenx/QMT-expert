"""Offline A-share rotation from the local minute archive.

Run from the repository root after prepare_minutes:
    python -m Stragety.ArchiveRotation.ArchiveRotation_v01_CrossSectional --cache output/analysis/archive_rotation/minute_cache --output output/analysis/archive_rotation/v01

Uses completed sessions for selection, executes at the next eligible minute,
and retains one shared cash and inventory account within each evaluation split.
See StrategicResearchDirectionsAndEffectivenessRecords.md for research gates.
"""

import numpy as np

from Stragety.ArchiveRotation.execution import Rule, run_cli


RULES = (
    Rule('trend_equal', 'trend', 12, 5, 0.0),
    Rule('trend_breadth', 'trend', 12, 5, 0.40),
    Rule('trend_concentrated', 'trend', 5, 5, 0.40),
    Rule('trend_slow', 'trend', 12, 10, 0.40),
    Rule('pullback_breadth', 'pullback', 12, 5, 0.40),
    Rule('pullback_concentrated', 'pullback', 5, 5, 0.40),
)

def make_features(close, turnover, _high, _low):
    # The archived price scale is unverified around corporate actions. Bound
    # feature jumps at the regular main-board limit and audit all held gaps.
    returns = (close / close.shift(1) - 1).clip(-0.10, 0.10)
    # Gaps remain missing, including for a suspended issue with stale marks.
    momentum = np.log1p(returns).rolling(60).sum()
    pullback = np.log1p(returns).rolling(5).sum()
    volatility = returns.rolling(20).std()
    liquid = turnover.rolling(20).median() >= 100_000
    up = momentum > 0
    breadth = up.where(momentum.notna() & liquid).mean(axis=1)
    eligible_trend = momentum.notna() & liquid
    trend = momentum.div(volatility.clip(lower=0.01)).where(eligible_trend)
    dip = (-pullback).where(eligible_trend & up & (pullback < 0))
    return {'trend': trend, 'pullback': dip}, breadth


if __name__ == "__main__":
    run_cli(RULES, make_features, __doc__)
