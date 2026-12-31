"""Test profitability and positive book/sales screens within small total caps.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v16_ProfitableSmallCaps --cache output/analysis/archive_rotation/minute_cache --daily-reference output/analysis/archive_rotation/daily_reference --fundamentals output/analysis/archive_rotation/fundamentals_2020 --output output/analysis/archive_rotation/v16

Rank 12 eligible stocks by low 20-day median total value. Exclude ST,
prices below CNY 3 and median turnover below CNY 5 million, using 60 valid
sessions and matching source closes. Compare no financial screen, positive
archived TTM PE, and positive TTM PE plus PB and TTM PS. Financial restatements
and disclosure availability are unverified, so these are research diagnostics.
Use rank-36 retention, five-session checks, daily refill and T+1 minute fills.
Two additional controls lag the archived profit signal by 20/60 sessions.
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
              for name, style in [('total_control', 'total'), ('total_profitable', 'profit'),
                                  ('total_profit_book_sales', 'quality'),
                                  ('total_profit_lag20', 'profit_lag20'),
                                  ('total_profit_lag60', 'profit_lag60')])


def scores_for(panel):
    active = panel.loc[panel.trading.eq(1)]
    keys = ('close', 'risk_warning', 'turnover_proxy', 'source_close', 'total_value_10k',
            'float_value_10k', 'pe_ttm', 'pb', 'ps_ttm')
    data = {key: active.pivot(index='day', columns='code', values=key) for key in keys}
    size = data['total_value_10k'].rolling(20, min_periods=15).median()
    floating = data['float_value_10k'].rolling(20, min_periods=15).median()
    allowed = (data['close'].rolling(60).count().ge(60) & data['close'].ge(3)
               & data['risk_warning'].eq(0) & data['turnover_proxy'].rolling(20).median().ge(50_000)
               & size.gt(0) & floating.gt(0) & (data['source_close'] - data['close']).abs().le(.011))
    profit = allowed & data['pe_ttm'].gt(0)
    quality = profit & data['pb'].gt(0) & data['ps_ttm'].gt(0)
    lag20 = allowed & data['pe_ttm'].shift(20).gt(0)
    lag60 = allowed & data['pe_ttm'].shift(60).gt(0)
    days = pd.Index(sorted(panel.day.unique()))
    return {style: -size.where(mask).rank(axis=1, pct=True).reindex(days)
            for style, mask in [('total', allowed), ('profit', profit), ('quality', quality),
                                ('profit_lag20', lag20), ('profit_lag60', lag60)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--fundamentals', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', choices=('development', 'continuous'), default='development')
    parser.add_argument('--rule', choices=tuple(rule.name for rule in RULES), nargs='+')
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
    rules = [rule for rule in RULES if args.rule is None or rule.name in args.rule]
    run_splits(panel, score, pd.Series(1., index=next(iter(score.values())).index),
               rules, splits, 100_000, args.output, args.stage, suspended)


if __name__ == '__main__':
    main()
