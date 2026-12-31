"""Test retaining low-turnover holdings while they remain near the entry rank.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v10_RankRetention --cache output/analysis/archive_rotation/minute_cache --daily-reference output/analysis/archive_rotation/daily_reference --output output/analysis/archive_rotation/v10

Select 12 stocks with the lowest 20-day median turnover, prices >= CNY 5
and median daily turnover >= CNY 5 million. Exclude ST. Compare 20-day
replacement against retaining incumbents within the first 36 ranks and
checking that retention condition every five sessions. Use next-session
minute fills, T+1, historical trading status and 100,000 initial cash.
Refill variants may add toward equal target values on later days, with
each new order still capped at 2% of the prior completed minute's volume.
Fills are additionally capped by 2% of realized execution-minute volume.
Parameter controls compare CNY 2/5/10 million turnover floors and 5/12 slots.
Price-floor controls compare CNY 2/3/5 with 12 slots and CNY 5 million turnover.
See StrategicResearchDirectionsAndEffectivenessRecords.md for results.
"""

import argparse
from pathlib import Path

import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


RULES = (
    Rule('turnover_replace20', 'turnover', 12, 20, 0),
    Rule('turnover_retain20', 'turnover', 12, 20, 0, retention_rank=36),
    Rule('turnover_retain5', 'turnover', 12, 5, 0, retention_rank=36),
    Rule('turnover_retain20_refill', 'turnover', 12, 20, 0,
         retention_rank=36, replenish=True),
    Rule('turnover_retain5_refill', 'turnover', 12, 5, 0,
         retention_rank=36, replenish=True),
    Rule('turnover_2m_retain5_refill', 'turnover_2m', 12, 5, 0,
         retention_rank=36, replenish=True),
    Rule('turnover_10m_retain5_refill', 'turnover_10m', 12, 5, 0,
         retention_rank=36, replenish=True),
    Rule('turnover_5slots_retain5_refill', 'turnover', 5, 5, 0,
         retention_rank=15, replenish=True),
    Rule('turnover_2m_5slots_retain5_refill', 'turnover_2m', 5, 5, 0,
         retention_rank=15, replenish=True),
    Rule('turnover_price2_retain5_refill', 'turnover_price2', 12, 5, 0,
         retention_rank=36, replenish=True),
    Rule('turnover_price3_retain5_refill', 'turnover_price3', 12, 5, 0,
         retention_rank=36, replenish=True),
)


def signals(panel):
    active = panel.loc[panel.trading.eq(1)]
    close = active.pivot(index='day', columns='code', values='close')
    value = active.pivot(index='day', columns='code', values='turnover_proxy')
    warning = active.pivot(index='day', columns='code', values='risk_warning')
    median_value = value.rolling(20).median()
    age = close.rolling(60).count().ge(60)
    allowed = age & warning.eq(0)
    days = pd.Index(sorted(panel.day.unique()))
    floors = {'turnover': (50_000, 5), 'turnover_2m': (20_000, 5),
              'turnover_10m': (100_000, 5), 'turnover_price2': (50_000, 2),
              'turnover_price3': (50_000, 3)}
    scores = {name: (-median_value).where(
        allowed & close.ge(price) & median_value.ge(floor)).reindex(days)
              for name, (floor, price) in floors.items()}
    return scores, pd.Series(1., index=days)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--rule', choices=tuple(rule.name for rule in RULES), nargs='+')
    args = parser.parse_args()
    years = range(MIN_YEAR, 2024)
    panel = load_panel(args.cache, years, args.supplement)
    refs = read_reference(args.daily_reference, years)
    panel = panel.merge(refs, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspended = set(refs.loc[refs.trading.eq(0), ['day', 'code']].itertuples(index=False, name=None))
    score, exposure = signals(panel)
    splits = {'train': (20200101, 20221231), 'validation': (20230101, 20231231)}
    rules = [rule for rule in RULES if args.rule is None or rule.name in args.rule]
    run_splits(panel, score, exposure, rules, splits, 100_000,
               args.output, 'development', suspended)


if __name__ == '__main__':
    main()
