"""Offline test of trend ranking versus independent trailing exits.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v19_TrendLifecycle --cache output/analysis/archive_rotation/minute_cache --supplement output/analysis/archive_rotation/supplemented_2020 --daily-reference output/analysis/archive_rotation/daily_reference --output output/analysis/archive_rotation/v19

Use only 2020+ data. Rank non-ST stocks by positive 60-session reference
momentum divided by 20-session volatility (floor 1%). Require CNY 5 price,
20-session median turnover >=CNY 10m and 60 valid returns. Hold 12 stocks;
check entries every five sessions and refill partial positions daily.
Compare rank-36 retention with exit after a 3-ATR decline from a 60-session
reference-price high or 120 sessions held, followed by ten-session cooldown.
Both exclude active trailing-stop candidates at entry. Orders use next-day
minutes, T+1, actual minute capacity and fees. This is not a live command.
See StrategicResearchDirectionsAndEffectivenessRecords.md for limitations.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR
from Stragety.ArchiveRotation.execution import ExitPlan, Rule, load_panel, run_splits
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


RULES = (
    Rule('trend_rank12', 'trend', 12, 5, 0, retention_rank=36, replenish=True),
    Rule('trend_hold12', 'trend', 12, 5, 0, replenish=True),
)


def signals(panel):
    active = panel.loc[panel.trading.eq(1) & panel.execution_preclose.gt(0)]
    data = {key: active.pivot(index='day', columns='code', values=key)
            for key in ('close', 'high', 'low', 'execution_preclose', 'risk_warning', 'turnover_proxy')}
    reference = data['execution_preclose']
    returns = data['close'] / reference - 1
    log_return = np.log1p(returns)
    momentum = log_return.rolling(60).sum()
    volatility = returns.rolling(20).std().clip(lower=.01)
    true_range = ((data['high'].where(data['high'].ge(reference), reference)
                   - data['low'].where(data['low'].le(reference), reference)) / reference)
    atr = true_range.rolling(20).mean()
    # A reference-neutral indicator does not settle account dividends/shares.
    path = log_return.fillna(0).cumsum()
    due = path.rolling(60).max().sub(path).ge(3 * atr) & atr.gt(0)
    eligible = (momentum.gt(0) & data['close'].ge(5) & data['risk_warning'].eq(0)
                & data['turnover_proxy'].rolling(20).median().ge(100_000) & ~due)
    score = momentum.div(volatility).where(eligible)
    days = pd.Index(sorted(panel.day.unique()))
    return score.reindex(days), due.reindex(days)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', choices=('development', 'continuous'), default='development')
    args = parser.parse_args()
    years = range(MIN_YEAR, 2024 if args.stage == 'development' else 2026)
    panel = load_panel(args.cache, years, args.supplement)
    reference = read_reference(args.daily_reference, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspended = set(reference.loc[reference.trading.eq(0), ['day', 'code']]
                    .itertuples(index=False, name=None))
    score, due = signals(panel)
    splits = ({'train': (20200101, 20221231), 'validation': (20230101, 20231231)}
              if args.stage == 'development' else {'continuous': (20200101, 20251231)})
    run_splits(panel, {'trend': score}, pd.Series(1., index=score.index), RULES,
               splits, 100_000, args.output, args.stage, suspended,
               {'trend_hold12': ExitPlan(due, 120, cooldown_sessions=10)})


if __name__ == '__main__':
    main()
