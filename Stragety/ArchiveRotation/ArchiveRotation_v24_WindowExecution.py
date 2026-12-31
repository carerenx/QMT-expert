"""Offline MA20 turnover strategy with fixed opening execution schedules.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v24_WindowExecution --cache output/analysis/archive_rotation/minute_cache --supplement output/analysis/archive_rotation/supplemented_completed_view_2020 --daily-reference output/analysis/archive_rotation/daily_reference --events output/analysis/archive_rotation/distribution_candidates_window_cash_decimal.json --notices output/analysis/archive_rotation/distribution_notices output/analysis/archive_rotation/distribution_notices_wide output/analysis/archive_rotation/distribution_notices_wide_000899 output/analysis/archive_rotation/distribution_notices_traded output/analysis/archive_rotation/distribution_notices_possible --output output/analysis/archive_rotation/v24_reviewed_cash --split train

Only 2020+ data. Price >=CNY 3, non-ST, 60 complete sessions, median 20-day
turnover >=CNY 5m and positive float size. Hold 12, retain rank 36, review
every five sessions, refill/trim daily. Risk on when the previous low-turnover
30% cohort reference-return index closes above MA20. Trade next session.
Compare original sell/buy 09:32/09:33, delayed 09:36/09:37, and sells at each
minute 09:32-09:36 followed by buys 09:37-09:40. Each child fill uses 2% of
the smaller prior/actual minute volume, lot rules, its own minimum commission
and actual timestamp. No buy-before-sell phases. Scheduled distribution
rights are included; dividend taxes remain unsettled. No live command.
See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

import argparse
from pathlib import Path

import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR, validate_days
from Stragety.ArchiveRotation.distribution_book import load_distributions
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


RULES = tuple(Rule(name, 'turnover', 12, 5, .5, daily_gate=True, retention_rank=36,
                   replenish=True, trim_excess_fraction=0.) for name in (
                       'window_control', 'window_delayed_once', 'window_sliced'))
SCHEDULES = {
    'window_delayed_once': ((936, True), (937, False)),
    'window_sliced': tuple((minute, True) for minute in range(932, 937))
                     + tuple((minute, False) for minute in range(937, 941)),
}


def features(panel):
    validate_days(panel.day)
    active = panel.loc[panel.trading.eq(1)]
    data = {key: active.pivot(index='day', columns='code', values=key)
            for key in ('close', 'risk_warning', 'turnover_proxy', 'float_value_proxy',
                        'execution_preclose')}
    turnover = data['turnover_proxy'].rolling(20).median()
    size = data['float_value_proxy'].rolling(20, min_periods=15).median()
    eligible = (data['close'].rolling(60).count().ge(60) & data['close'].ge(3)
                & data['risk_warning'].eq(0) & turnover.ge(50_000) & size.gt(0))
    ranks = turnover.where(eligible).rank(axis=1, pct=True)
    members = ranks.le(.30).shift(1, fill_value=False)
    returns = data['close'].div(data['execution_preclose'].where(data['execution_preclose'].gt(0))) - 1
    cohort_return = returns.where(members).mean(axis=1)
    index = (1 + cohort_return).cumprod()
    days = pd.Index(sorted(panel.day.unique()))
    gate = index.gt(index.rolling(20).mean()).astype(float).reindex(days)
    diagnostic = pd.DataFrame({'return': cohort_return, 'index': index, 'risk_on': gate}).reindex(days)
    return (-ranks).reindex(days), gate, diagnostic


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--supplement', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--events', type=Path, required=True)
    parser.add_argument('--notices', type=Path, nargs='+', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--split', choices=('train', 'validation'), default='train')
    parser.add_argument('--rule', choices=tuple(rule.name for rule in RULES), nargs='+')
    args = parser.parse_args()
    if args.split == 'validation' and not args.rule:
        parser.error('validation requires explicit frozen --rule choices')
    years = range(MIN_YEAR, 2023 if args.split == 'train' else 2024)
    fields = ['day', 'code', 'open', 'close', 'high', 'low', 'turnover_proxy']
    fields += [f'{field}_{minute}' for minute in range(931, 941) for field in ('open', 'high', 'low', 'volume')]
    panel = load_panel(args.cache, years, args.supplement, fields)
    reference = read_reference(args.daily_reference, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspended = set(reference.loc[reference.trading.eq(0), ['day', 'code']]
                    .itertuples(index=False, name=None))
    score, gate, diagnostic = features(panel)
    events = load_distributions(args.events, args.notices, reference)
    split = {args.split: (20200101, 20221231) if args.split == 'train' else (20230101, 20231231)}
    rules = [rule for rule in RULES if args.rule is None or rule.name in args.rule]
    run_splits(panel, {'turnover': score}, gate, rules, split, 100_000, args.output,
               args.split, suspended, distribution_events=events, execution_schedules=SCHEDULES)
    diagnostic.to_csv(args.output / f'{args.split}_cohort_index.csv')


if __name__ == '__main__':
    main()
