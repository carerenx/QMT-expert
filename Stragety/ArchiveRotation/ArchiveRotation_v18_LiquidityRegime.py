"""Offline small-liquidity cohort risk gates on equal-weight turnover rotation.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v18_LiquidityRegime --cache output/analysis/archive_rotation/minute_cache --supplement output/analysis/archive_rotation/supplemented_2020 --daily-reference output/analysis/archive_rotation/daily_reference --output output/analysis/archive_rotation/v18

Use only 2020+ data. Rank eligible non-ST stocks by 20-day median turnover,
requiring price >=3, turnover >=CNY 5m, positive inferred float value and 60
valid sessions. Hold 12, retain through rank 36, check every five sessions,
refill and trim toward equal weights daily. Compare ungated trading against
a cohort index above MA20 or within 10% of its 60-session high. The index
uses equal-weight daily reference returns of the PREVIOUS session's bottom
30% turnover cohort. Signals after close execute next-session minute orders.
Reference returns are a risk indicator, not settled corporate-action cash.
For scheduled gross-rights checks, add --rule cohort_ma20 --distributions
PATH --notices DIR [DIR ...] and use a separate --output. Dividend taxes
remain unsettled; this check cannot establish the requested net-return target.
See StrategicResearchDirectionsAndEffectivenessRecords.md; no live command.
Frozen 2026-01-05..04-10 check (only after source/active-day verification):
    python -m Stragety.ArchiveRotation.ArchiveRotation_v18_LiquidityRegime --cache output/analysis/archive_rotation/minute_forward_2026 --daily-reference output/analysis/archive_rotation/reference_forward_2026 --output output/analysis/archive_rotation/v18_forward_2026 --stage forward2026 --rule equal_control
For gross rights, additionally supply --distributions PATH --notices DIR
[DIR ...]. Use explicit --rule cohort_ma20 with a separate output for the
other frozen candidate. Only 2025 is warmup; no pre-2020 data or live orders.
Continuous 2020-01-01..2026-04-10 account, with no cash/holding reset:
    python -m Stragety.ArchiveRotation.ArchiveRotation_v18_LiquidityRegime --cache output/analysis/archive_rotation/minute_continuous_2026 --daily-reference output/analysis/archive_rotation/reference_continuous_2026 --output output/analysis/archive_rotation/v18_continuous_2026 --stage continuous2026 --rule equal_control
Use the same gross-rights arguments above and explicit cohort_ma20 for the
other candidate. Source coverage must be verified before this check.
"""

import argparse
from pathlib import Path

import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR
from Stragety.ArchiveRotation.distribution_book import load_distributions
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


RULES = tuple(Rule(name, 'turnover', 12, 5, threshold, daily_gate=bool(threshold),
                   retention_rank=36, replenish=True, trim_excess_fraction=0.)
              for name, threshold in [('equal_control', 0), ('cohort_ma20', .5),
                                      ('cohort_drawdown10', .5)])


def features(panel):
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
    score = (-ranks).reindex(days)
    gates = {'equal_control': pd.Series(1., index=days),
             'cohort_ma20': index.gt(index.rolling(20).mean()).astype(float).reindex(days),
             'cohort_drawdown10': index.ge(index.rolling(60).max() * .90).astype(float).reindex(days)}
    diagnostic = pd.DataFrame({'return': cohort_return, 'index': index,
                               'quoted_members': returns.where(members).count(axis=1),
                               'prior_members': members.sum(axis=1)}).reindex(days)
    return score, gates, diagnostic


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', choices=('development', 'continuous', 'forward2026', 'continuous2026'), default='development')
    parser.add_argument('--rule', choices=tuple(rule.name for rule in RULES))
    parser.add_argument('--distributions', type=Path)
    parser.add_argument('--notices', type=Path, nargs='+')
    args = parser.parse_args()
    if args.distributions is not None and not args.notices:
        parser.error('--distributions requires original --notices directories')
    if args.stage in ('forward2026', 'continuous2026') and args.rule not in ('equal_control', 'cohort_ma20'):
        parser.error('2026 checks require an explicit frozen equal_control or cohort_ma20 rule')
    years = ((2025, 2026) if args.stage == 'forward2026' else
             range(MIN_YEAR, {'development': 2024, 'continuous': 2026, 'continuous2026': 2027}[args.stage]))
    panel = load_panel(args.cache, years, args.supplement)
    reference = read_reference(args.daily_reference, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    if args.stage in ('forward2026', 'continuous2026') and (
            panel.loc[panel.day.ge(20260101), 'day'].min() != 20260105 or panel.day.max() != 20260410):
        parser.error('2026 checks require the frozen verified January 5-April 10 scope')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspended = set(reference.loc[reference.trading.eq(0), ['day', 'code']]
                    .itertuples(index=False, name=None))
    score, gates, diagnostic = features(panel)
    splits = ({'train': (20200101, 20221231), 'validation': (20230101, 20231231)}
              if args.stage == 'development' else {'continuous': (20200101, 20251231)})
    if args.stage == 'forward2026':
        splits = {'forward2026': (20260105, 20260410)}
    elif args.stage == 'continuous2026':
        splits = {'continuous2026': (20200101, 20260410)}
    events = load_distributions(args.distributions, args.notices, reference) if args.distributions is not None else None
    for rule in RULES:
        if args.rule is not None and rule.name != args.rule:
            continue
        output = args.output / rule.name
        run_splits(panel, {'turnover': score}, gates[rule.name], [rule], splits, 100_000,
                   output, args.stage, suspended, distribution_events=events)
        diagnostic.assign(risk_on=gates[rule.name]).to_csv(output / 'cohort_index.csv')


if __name__ == '__main__':
    main()
