"""Offline MA20 trend control with a fixed panic-recovery exposure window.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v26_CohortRecovery --cache output/analysis/archive_rotation/minute_cache --supplement output/analysis/archive_rotation/supplemented_completed_view_2020 --daily-reference output/analysis/archive_rotation/daily_reference --events output/analysis/archive_rotation/distribution_candidates_v25_reviewed.json --notices output/analysis/archive_rotation/distribution_notices output/analysis/archive_rotation/distribution_notices_wide output/analysis/archive_rotation/distribution_notices_wide_000899 output/analysis/archive_rotation/distribution_notices_traded output/analysis/archive_rotation/distribution_notices_possible output/analysis/archive_rotation/distribution_notices_v25 output/analysis/archive_rotation/distribution_notices_v25_probe_bare output/analysis/archive_rotation/distribution_notices_v25_missing_title --output output/analysis/archive_rotation/v26 --split train

Use only 2020+ data. Non-ST, price >=CNY 3, 60 complete closes, median
20-day turnover >=CNY 5m, positive float size. Rank by low median turnover.
The prior bottom-30% cohort defines the reference-return index. Primary
gate: index above MA20. Secondary gate: index still below/equal MA20,
preceding five-session compounded return <=-8%, current return >1%.
Each secondary trigger permits exposure for five close signals, including
the trigger; repeated triggers extend the window. Compare primary only,
secondary only, and their union. Primary takes precedence in the union.
Hold 12, retain rank 36, review every five sessions, refill/trim daily.
Next-session 09:32 sells/09:33 buys obey T+1, fees and minute capacity.
Scheduled gross rights included, dividend tax unsettled. No live command.
For the already-viewed six-year diagnostic, change --split to continuous,
set a new --output and supply explicit frozen --rule names.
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
                       'recovery_control', 'recovery_only', 'recovery_combined'))


def recovery_gates(cohort_return):
    validate_days(cohort_return.index)
    index = (1 + cohort_return).cumprod()
    mean = index.rolling(20).mean()
    trend = index.gt(mean)
    prior_five = (index / index.shift(5) - 1).shift(1)
    trigger = ~trend & mean.notna() & prior_five.le(-.08) & cohort_return.gt(.01)
    recovery = trigger.rolling(5, min_periods=1).max().gt(0)
    gates = {'recovery_control': trend.astype(float),
             'recovery_only': recovery.astype(float),
             'recovery_combined': (trend | recovery).astype(float)}
    diagnostic = pd.DataFrame({'return': cohort_return, 'index': index, 'ma20': mean,
                               'prior_five_return': prior_five, 'trigger': trigger,
                               'recovery': recovery, 'trend': trend})
    return gates, diagnostic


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
    gates, diagnostic = recovery_gates(cohort_return)
    days = pd.Index(sorted(panel.day.unique()))
    return (-ranks).reindex(days), {name: gate.reindex(days) for name, gate in gates.items()}, diagnostic.reindex(days)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--supplement', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--events', type=Path, required=True)
    parser.add_argument('--notices', type=Path, nargs='+', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--split', choices=('train', 'validation', 'continuous'), default='train')
    parser.add_argument('--rule', choices=tuple(rule.name for rule in RULES), nargs='+')
    args = parser.parse_args()
    if args.split != 'train' and not args.rule:
        parser.error('non-training evaluation requires explicit frozen --rule choices')
    years = range(MIN_YEAR, {'train': 2023, 'validation': 2024, 'continuous': 2026}[args.split])
    panel = load_panel(args.cache, years, args.supplement)
    reference = read_reference(args.daily_reference, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspended = set(reference.loc[reference.trading.eq(0), ['day', 'code']]
                    .itertuples(index=False, name=None))
    score, gates, diagnostic = features(panel)
    events = load_distributions(args.events, args.notices, reference)
    split = {args.split: {'train': (20200101, 20221231), 'validation': (20230101, 20231231),
                          'continuous': (20200101, 20251231)}[args.split]}
    args.output.mkdir(parents=True, exist_ok=True)
    diagnostic.to_csv(args.output / f'{args.split}_cohort_index.csv', index_label='day')
    for rule in RULES:
        if args.rule is not None and rule.name not in args.rule:
            continue
        run_splits(panel, {'turnover': score}, gates[rule.name], [rule], split, 100_000,
                   args.output / rule.name, args.split, suspended, distribution_events=events)


if __name__ == '__main__':
    main()
