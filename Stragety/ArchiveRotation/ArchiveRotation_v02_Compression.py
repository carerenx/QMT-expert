"""Offline A-share rotation into low-range stocks with a positive 60-day trend.

Run after prepare_minutes from the repository root:
    python -m Stragety.ArchiveRotation.ArchiveRotation_v02_Compression --cache output/analysis/archive_rotation/minute_cache --output output/analysis/archive_rotation/v02

Rank completed sessions by low 5-day average (high-low)/close, subject to
the 60-day trend and liquidity screens. Rebalance every 20 sessions.
An optional research variant uses a 40% breadth gate at rebalance.
See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

import numpy as np

from Stragety.ArchiveRotation.execution import Rule, run_cli


RULES = (
    Rule('compression_20', 'compression', 12, 20, 0.0),
    Rule('compression_20_breadth', 'compression', 12, 20, 0.40),
    Rule('compression_20_concentrated', 'compression', 5, 20, 0.40),
)


def make_features(close, turnover, high, low):
    returns = (close / close.shift(1) - 1).clip(-0.10, 0.10)
    momentum = np.log1p(returns).rolling(60).sum()
    liquid = turnover.rolling(20).median() >= 100_000
    up = momentum > 0
    breadth = up.where(momentum.notna() & liquid).mean(axis=1)
    compression = -((high - low) / close).rolling(5).mean()
    return {'compression': compression.where(up & liquid)}, breadth


if __name__ == '__main__':
    run_cli(RULES, make_features, __doc__)
