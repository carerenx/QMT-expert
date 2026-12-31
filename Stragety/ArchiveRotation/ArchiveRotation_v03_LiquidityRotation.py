"""Offline A-share rotation testing whether lower turnover earns a premium.

Run after prepare_minutes from the repository root:
    python -m Stragety.ArchiveRotation.ArchiveRotation_v03_LiquidityRotation --cache output/analysis/archive_rotation/minute_cache --output output/analysis/archive_rotation/v03

Only buy prices of at least CNY 5 and median session turnover of at least
CNY 5 million. Rank by turnover or a turnover/volatility blend and rebalance
every 20 sessions. Execution, costs and T+1 match the previous experiments.
See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

import numpy as np

from Stragety.ArchiveRotation.execution import Rule, run_cli


RULES = (
    Rule('lower_turnover_20', 'turnover', 12, 20, 0.0),
    Rule('lower_turnover_20_breadth', 'turnover', 12, 20, 0.40),
    Rule('lower_turnover_low_vol_20', 'turnover_vol', 12, 20, 0.0),
)


def make_features(close, turnover, _high, _low):
    returns = (close / close.shift(1) - 1).clip(-0.10, 0.10)
    momentum = np.log1p(returns).rolling(60).sum()
    median_turnover = turnover.rolling(20).median()
    tracked = momentum.notna()
    breadth = (momentum > 0).where(tracked & (median_turnover >= 100_000)).mean(axis=1)
    eligible = tracked & (close >= 5) & (median_turnover >= 50_000)
    turnover_rank = median_turnover.where(eligible).rank(axis=1, pct=True)
    volatility_rank = returns.rolling(20).std().where(eligible).rank(axis=1, pct=True)
    return {'turnover': -turnover_rank,
            'turnover_vol': -(turnover_rank + volatility_rank) / 2}, breadth


if __name__ == '__main__':
    run_cli(RULES, make_features, __doc__)
