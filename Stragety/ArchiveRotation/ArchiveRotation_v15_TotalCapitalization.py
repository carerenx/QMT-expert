"""Compare directly archived total capitalization with float size and turnover.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v15_TotalCapitalization --cache output/analysis/archive_rotation/minute_cache --daily-reference output/analysis/archive_rotation/daily_reference --fundamentals output/analysis/archive_rotation/fundamentals_2020 --output output/analysis/archive_rotation/v15

Twelve positions, five-session ranking, rank-36 retention and daily refill.
Use 60 valid sessions, non-ST status and median turnover >= CNY 5 million.
Compare low turnover, directly archived float value and total value at a
CNY 3 price floor; one total-value control uses CNY 1. Execution uses real
minute capacity and T+1. See the research record for source limitations.
"""

import argparse
from pathlib import Path

import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference
from Stragety.ArchiveRotation.prepare_fundamentals import load_fundamentals


RULES = tuple(Rule(name, style, 12, 5, 0, retention_rank=36, replenish=True)
              for name, style in [('actual_turnover', 'turnover'), ('actual_float_size', 'float'),
                                  ('actual_total_size', 'total'), ('total_price1', 'total_price1')])


def make_scores(panel):
    active = panel.loc[panel.trading.eq(1)]
    keys = ('close', 'risk_warning', 'turnover_proxy', 'source_close', 'total_value_10k', 'float_value_10k')
    data = {key: active.pivot(index='day', columns='code', values=key) for key in keys}
    value = data['turnover_proxy'].rolling(20).median()
    total = data['total_value_10k'].rolling(20, min_periods=15).median()
    floating = data['float_value_10k'].rolling(20, min_periods=15).median()
    verified = (data['source_close'] - data['close']).abs().le(.011)
    base = (data['close'].rolling(60).count().ge(60) & data['risk_warning'].eq(0)
            & value.ge(50_000) & total.gt(0) & floating.gt(0) & verified)
    common = base & data['close'].ge(3)
    scores = {'turnover': -value.where(common).rank(axis=1, pct=True),
              'float': -floating.where(common).rank(axis=1, pct=True),
              'total': -total.where(common).rank(axis=1, pct=True),
              'total_price1': -total.where(base & data['close'].ge(1)).rank(axis=1, pct=True)}
    days = pd.Index(sorted(panel.day.unique()))
    return {name: score.reindex(days) for name, score in scores.items()}, pd.Series(1., index=days)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--fundamentals', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', choices=('development', 'continuous'), default='development')
    args = parser.parse_args()
    years = range(MIN_YEAR, 2024 if args.stage == 'development' else 2026)
    panel = load_panel(args.cache, years, args.supplement)
    reference = read_reference(args.daily_reference, years)
    capital = load_fundamentals(args.fundamentals, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel = panel.merge(capital, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    scores, exposure = make_scores(panel)
    suspended = set(reference.loc[reference.trading.eq(0), ['day', 'code']]
                    .itertuples(index=False, name=None))
    splits = ({'train': (20200101, 20221231), 'validation': (20230101, 20231231)}
              if args.stage == 'development' else {'continuous': (20200101, 20251231)})
    run_splits(panel, scores, exposure, RULES, splits, 100_000, args.output, args.stage, suspended)


if __name__ == '__main__':
    main()
