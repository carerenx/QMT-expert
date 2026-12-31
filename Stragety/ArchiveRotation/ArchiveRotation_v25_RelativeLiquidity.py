"""Offline comparison of absolute and relative low-turnover rankings.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v25_RelativeLiquidity --cache output/analysis/archive_rotation/minute_cache --supplement output/analysis/archive_rotation/supplemented_completed_view_2020 --daily-reference output/analysis/archive_rotation/daily_reference --events output/analysis/archive_rotation/distribution_candidates_v25_reviewed.json --notices output/analysis/archive_rotation/distribution_notices output/analysis/archive_rotation/distribution_notices_wide output/analysis/archive_rotation/distribution_notices_wide_000899 output/analysis/archive_rotation/distribution_notices_traded output/analysis/archive_rotation/distribution_notices_possible output/analysis/archive_rotation/distribution_notices_v25 output/analysis/archive_rotation/distribution_notices_v25_probe_bare output/analysis/archive_rotation/distribution_notices_v25_missing_title --output output/analysis/archive_rotation/v25_reviewed --split train

Only 2020+ inputs. Require 65 complete turnover sessions, price >=CNY 3,
non-ST, positive float size and 20-day median turnover >=CNY 5m. Inside the
lowest-turnover 30%, compare absolute turnover with the lowest ratio of
latest five-day median turnover to the preceding 60-day median (no overlap).
Common risk gate: prior low-turnover cohort reference-return index above
MA20. Hold 12 stocks, retain rank 36, review every five sessions, refill and
trim daily. Next-session 09:32 sells/09:33 buys obey T+1, minute capacity,
lot rules, fees and slippage. Include scheduled gross distribution rights;
dividend tax unsettled. No live command. See the research record.
"""

import argparse
from pathlib import Path

import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR, validate_days
from Stragety.ArchiveRotation.distribution_book import load_distributions
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


RULES = tuple(Rule(name, style, 12, 5, .5, daily_gate=True, retention_rank=36,
                   replenish=True, trim_excess_fraction=0.) for name, style in (
                       ('relative_control', 'control'), ('relative_drought', 'drought')))


def features(panel):
    validate_days(panel.day)
    active = panel.loc[panel.trading.eq(1)]
    data = {key: active.pivot(index='day', columns='code', values=key)
            for key in ('close', 'risk_warning', 'turnover_proxy', 'float_value_proxy',
                        'execution_preclose')}
    amount = data['turnover_proxy']
    turnover = amount.rolling(20).median()
    size = data['float_value_proxy'].rolling(20, min_periods=15).median()
    eligible = (data['close'].rolling(60).count().ge(60) & data['close'].ge(3)
                & data['risk_warning'].eq(0) & turnover.ge(50_000) & size.gt(0))
    ranks = turnover.where(eligible).rank(axis=1, pct=True)
    members = ranks.le(.30).shift(1, fill_value=False)
    returns = data['close'].div(data['execution_preclose'].where(data['execution_preclose'].gt(0))) - 1
    cohort_return = returns.where(members).mean(axis=1)
    index = (1 + cohort_return).cumprod()
    prior = amount.rolling(60).median().shift(5)
    ratio = amount.rolling(5).median() / prior.where(prior.gt(0))
    pool = ranks.le(.30) & amount.rolling(65).count().eq(65) & ratio.notna()
    days = pd.Index(sorted(panel.day.unique()))
    scores = {'control': -ranks.where(pool), 'drought': -ratio.where(pool)}
    scores = {name: frame.reindex(days) for name, frame in scores.items()}
    gate = index.gt(index.rolling(20).mean()).astype(float).reindex(days)
    diagnostic = pd.DataFrame({'return': cohort_return, 'index': index, 'risk_on': gate,
                               'eligible_candidates': pool.sum(axis=1)}).reindex(days)
    return scores, gate, diagnostic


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
    panel = load_panel(args.cache, years, args.supplement)
    reference = read_reference(args.daily_reference, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspended = set(reference.loc[reference.trading.eq(0), ['day', 'code']]
                    .itertuples(index=False, name=None))
    scores, gate, diagnostic = features(panel)
    events = load_distributions(args.events, args.notices, reference)
    split = {args.split: (20200101, 20221231) if args.split == 'train' else (20230101, 20231231)}
    rules = [rule for rule in RULES if args.rule is None or rule.name in args.rule]
    run_splits(panel, scores, gate, rules, split, 100_000, args.output,
               args.split, suspended, distribution_events=events)
    diagnostic.to_csv(args.output / f'{args.split}_cohort_index.csv')


if __name__ == '__main__':
    main()
