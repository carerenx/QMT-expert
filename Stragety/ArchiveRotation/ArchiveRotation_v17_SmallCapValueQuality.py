"""Offline valuation/quality comparison within profitable small total caps.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v17_SmallCapValueQuality --cache output/analysis/archive_rotation/minute_cache --supplement output/analysis/archive_rotation/supplemented_2020 --daily-reference output/analysis/archive_rotation/daily_reference --fundamentals output/analysis/archive_rotation/fundamentals_2020 --output output/analysis/archive_rotation/v17

Use only 2020+ observations. Require 60 valid sessions, non-ST, price >=3,
20-session median turnover >=CNY 5m, matching source closes and positive
TTM PE/PB/TTM PS. Within the smallest 30% by median total capitalization,
compare low turnover, low valuation and high PB/PE (earnings/book proxy).
Hold 12 stocks, check every five sessions, retain through rank 36, refill
daily. T+1 orders use next-day minute capacity and fees. Archived financial
publication/revision timing is unverified; this is research, not a live entry.
See StrategicResearchDirectionsAndEffectivenessRecords.md for evidence.
"""

import argparse
from pathlib import Path

import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference
from Stragety.ArchiveRotation.prepare_fundamentals import load_fundamentals


RULES = tuple(Rule(name, style, 12, 5, 0, retention_rank=36, replenish=True)
              for name, style in [('small_turnover', 'turnover'),
                                  ('small_value', 'value'), ('small_quality', 'quality')])


def scores_for(panel):
    active = panel.loc[panel.trading.eq(1)]
    keys = ('close', 'risk_warning', 'turnover_proxy', 'source_close',
            'total_value_10k', 'pe_ttm', 'pb', 'ps_ttm')
    data = {key: active.pivot(index='day', columns='code', values=key) for key in keys}
    size = data['total_value_10k'].rolling(20, min_periods=15).median()
    turnover = data['turnover_proxy'].rolling(20).median()
    allowed = (data['close'].rolling(60).count().ge(60) & data['close'].ge(3)
               & data['risk_warning'].eq(0) & turnover.ge(50_000) & size.gt(0)
               & (data['source_close'] - data['close']).abs().le(.011)
               & data['pe_ttm'].gt(0) & data['pb'].gt(0) & data['ps_ttm'].gt(0))
    small = allowed & size.where(allowed).rank(axis=1, pct=True).le(.30)
    value = sum(data[key].where(small).rank(axis=1, pct=True)
                for key in ('pe_ttm', 'pb', 'ps_ttm')) / 3
    quality = (data['pb'] / data['pe_ttm']).where(small)
    days = pd.Index(sorted(panel.day.unique()))
    return {'turnover': -turnover.where(small).rank(axis=1, pct=True).reindex(days),
            'value': -value.reindex(days),
            'quality': quality.rank(axis=1, pct=True).reindex(days)}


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
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel = panel.merge(load_fundamentals(args.fundamentals, years),
                        on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    score = scores_for(panel)
    suspended = set(reference.loc[reference.trading.eq(0), ['day', 'code']]
                    .itertuples(index=False, name=None))
    splits = ({'train': (20200101, 20221231), 'validation': (20230101, 20231231)}
              if args.stage == 'development' else {'continuous': (20200101, 20251231)})
    run_splits(panel, score, pd.Series(1., index=next(iter(score.values())).index),
               RULES, splits, 100_000, args.output, args.stage, suspended)


if __name__ == '__main__':
    main()
