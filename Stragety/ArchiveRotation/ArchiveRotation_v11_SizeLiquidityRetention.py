"""Compare float size with liquidity ranking under the same retention execution.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v11_SizeLiquidityRetention --cache output/analysis/archive_rotation/minute_cache --daily-reference output/analysis/archive_rotation/daily_reference --output output/analysis/archive_rotation/v11

Keep 12 equal target positions, check ranks every five sessions and retain
incumbents within rank 36. Exclude ST, prices below CNY 3, daily turnover
medians below CNY 5 million and stocks without 60 valid sessions. Compare
turnover, inferred float value and their equal rank blend. Add toward target
on later days, using T+1, actual minute capacity and historical status.
See StrategicResearchDirectionsAndEffectivenessRecords.md.
Additional size controls use CNY 1 and CNY 2 floors with identical liquidity.
"""

import argparse
from pathlib import Path

import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


RULES = (
    Rule('turnover_retention', 'turnover', 12, 5, 0, retention_rank=36, replenish=True),
    Rule('size_retention', 'size', 12, 5, 0, retention_rank=36, replenish=True),
    Rule('size_turnover_retention', 'blend', 12, 5, 0, retention_rank=36, replenish=True),
    Rule('size_price1_retention', 'size_price1', 12, 5, 0, retention_rank=36, replenish=True),
    Rule('size_price2_retention', 'size_price2', 12, 5, 0, retention_rank=36, replenish=True),
)


def signals(panel):
    active = panel.loc[panel.trading.eq(1)]
    wide = {name: active.pivot(index='day', columns='code', values=name)
            for name in ('close', 'risk_warning', 'turnover_proxy', 'float_value_proxy')}
    turnover = wide['turnover_proxy'].rolling(20).median()
    size = wide['float_value_proxy'].rolling(20, min_periods=15).median()
    age = wide['close'].rolling(60).count().ge(60)
    allowed = age & wide['close'].ge(3) & wide['risk_warning'].eq(0) & turnover.ge(50_000)
    # Both rankings use the same pool where a finite float estimate exists.
    allowed &= size.gt(0)
    t_rank = turnover.where(allowed).rank(axis=1, pct=True)
    s_rank = size.where(allowed).rank(axis=1, pct=True)
    days = pd.Index(sorted(panel.day.unique()))
    scores = {'turnover': -t_rank, 'size': -s_rank, 'blend': -(t_rank + s_rank) / 2}
    for price in (1, 2):
        pool = age & wide['close'].ge(price) & wide['risk_warning'].eq(0) & turnover.ge(50_000) & size.gt(0)
        scores[f'size_price{price}'] = -size.where(pool).rank(axis=1, pct=True)
    return {name: value.reindex(days) for name, value in scores.items()}, pd.Series(1., index=days)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', choices=('development', 'holdout', 'continuous'), default='development')
    parser.add_argument('--rule', choices=tuple(rule.name for rule in RULES), nargs='+')
    args = parser.parse_args()
    if args.stage == 'holdout' and (args.rule is None or len(args.rule) != 1):
        parser.error('holdout requires one frozen rule')
    years = range(MIN_YEAR, 2024 if args.stage == 'development' else 2026)
    panel = load_panel(args.cache, years, args.supplement)
    reference = read_reference(args.daily_reference, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspended = set(reference.loc[reference.trading.eq(0), ['day', 'code']]
                    .itertuples(index=False, name=None))
    scores, exposure = signals(panel)
    splits = ({'train': (20200101, 20221231), 'validation': (20230101, 20231231)}
              if args.stage == 'development' else {'holdout': (20240101, 20251231)})
    if args.stage == 'continuous':
        splits = {'continuous': (20200101, 20251231)}
    rules = [rule for rule in RULES if args.rule is None or rule.name in args.rule]
    run_splits(panel, scores, exposure, rules, splits, 100_000, args.output, args.stage, suspended)


if __name__ == '__main__':
    main()
