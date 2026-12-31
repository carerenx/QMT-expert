"""Compare excess-weight sales with the existing low-turnover refill strategy.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v13_WeightRebalance --cache output/analysis/archive_rotation/minute_cache --daily-reference output/analysis/archive_rotation/daily_reference --output output/analysis/archive_rotation/v13

Rank 12 stocks by low 20-day turnover with CNY 3 and CNY 5 million floors.
Retain incumbents within rank 36, check rankings every five sessions and
refill toward equal value. Compare no trimming, a 20% relative overweight
band and daily equal-weight sales. Size sales from prior completed marks,
then apply next-session price, T+1, lot and actual minute capacity constraints.
See StrategicResearchDirectionsAndEffectivenessRecords.md.
For scheduled gross-rights diagnostics only, add --distributions PATH and
--notices DIR [DIR ...], using a separate --output. Taxes remain unsettled;
these diagnostics cannot establish the requested net-return target.
"""

import argparse
from pathlib import Path

import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR
from Stragety.ArchiveRotation.distribution_book import load_distributions
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


RULES = (
    Rule('refill_control', 'turnover', 12, 5, 0, retention_rank=36, replenish=True),
    Rule('weight_band20', 'turnover', 12, 5, 0, retention_rank=36, replenish=True, trim_excess_fraction=.20),
    Rule('weight_equal', 'turnover', 12, 5, 0, retention_rank=36, replenish=True, trim_excess_fraction=0.),
)


def scores_for(panel):
    active = panel.loc[panel.trading.eq(1)]
    data = {key: active.pivot(index='day', columns='code', values=key)
            for key in ('close', 'risk_warning', 'turnover_proxy', 'float_value_proxy')}
    turnover = data['turnover_proxy'].rolling(20).median()
    size = data['float_value_proxy'].rolling(20, min_periods=15).median()
    eligible = (data['close'].rolling(60).count().ge(60) & data['close'].ge(3)
                & data['risk_warning'].eq(0) & turnover.ge(50_000) & size.gt(0))
    return (-turnover.where(eligible).rank(axis=1, pct=True)).reindex(sorted(panel.day.unique()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', choices=('development', 'assessment', 'continuous'), default='development')
    parser.add_argument('--rule', choices=tuple(rule.name for rule in RULES))
    parser.add_argument('--distributions', type=Path)
    parser.add_argument('--notices', type=Path, nargs='+')
    args = parser.parse_args()
    if args.distributions is not None and not args.notices:
        parser.error('--distributions requires original --notices directories')
    years = range(MIN_YEAR, 2024 if args.stage == 'development' else 2026)
    panel = load_panel(args.cache, years, args.supplement)
    reference = read_reference(args.daily_reference, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspended = set(reference.loc[reference.trading.eq(0), ['day', 'code']]
                    .itertuples(index=False, name=None))
    score = scores_for(panel)
    splits = {'train': (20200101, 20221231), 'validation': (20230101, 20231231)}
    if args.stage == 'assessment':
        splits = {'followup': (20240101, 20251231)}
    elif args.stage == 'continuous':
        splits = {'continuous': (20200101, 20251231)}
    events = load_distributions(args.distributions, args.notices, reference) if args.distributions is not None else None
    rules = [rule for rule in RULES if args.rule is None or rule.name == args.rule]
    run_splits(panel, {'turnover': score}, pd.Series(1., index=score.index), rules, splits,
               100_000, args.output, args.stage, suspended, distribution_events=events)


if __name__ == '__main__':
    main()
