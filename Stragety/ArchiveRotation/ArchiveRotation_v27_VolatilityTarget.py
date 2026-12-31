"""Offline volatility sizing of the low-turnover equal-weight portfolio.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v27_VolatilityTarget --root output/analysis/archive_rotation --output output/analysis/archive_rotation/v27 --split train

Only 2020+ data; non-ST, price>=3, 60 closes, median20 turnover>=CNY5m,
positive float size. Hold12, retain rank36, review5 sessions, daily refill
and equal-value trim. Prior bottom30% turnover cohort reference returns
define trailing20 sample volatility, annualized sqrt252. Target stock weight
min(1,20%/volatility), zero until complete window, no leverage. Matched
control uses weight1 only on the same valid-volatility dates. Both execute
prior-close signals at next09:32 sells/09:33 buys; fees, lots, actual minute
capacity and T+1 apply. Gross scheduled rights, dividend tax unsettled.
No live command. --split validation/continuous requires frozen --rule names
and a separate output. Details: StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR, validate_days
from Stragety.ArchiveRotation.distribution_book import load_distributions
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


RULES = tuple(Rule(name, 'turnover', 12, 5, 0, retention_rank=36,
                   replenish=True, trim_excess_fraction=0.)
              for name in ('volatility_control', 'volatility_target20'))


def volatility_weights(cohort_return):
    validate_days(cohort_return.index)
    volatility = cohort_return.rolling(20).std(ddof=1) * np.sqrt(252)
    weights = {'volatility_control': volatility.notna().astype(float),
               'volatility_target20': (.20 / volatility).clip(upper=1).fillna(0)}
    return weights, volatility


def features(panel):
    validate_days(panel.day)
    active = panel.loc[panel.trading.eq(1)]
    data = {key: active.pivot(index='day', columns='code', values=key)
            for key in ('close', 'risk_warning', 'turnover_proxy', 'float_value_proxy', 'execution_preclose')}
    turnover = data['turnover_proxy'].rolling(20).median()
    size = data['float_value_proxy'].rolling(20, min_periods=15).median()
    eligible = (data['close'].rolling(60).count().ge(60) & data['close'].ge(3)
                & data['risk_warning'].eq(0) & turnover.ge(50_000) & size.gt(0))
    ranks = turnover.where(eligible).rank(axis=1, pct=True)
    members = ranks.le(.30).shift(1, fill_value=False)
    returns = data['close'].div(data['execution_preclose'].where(data['execution_preclose'].gt(0))) - 1
    cohort_return = returns.where(members).mean(axis=1)
    weights, volatility = volatility_weights(cohort_return)
    days = pd.Index(sorted(panel.day.unique()))
    diagnostic = pd.DataFrame(dict(cohort_return=cohort_return, volatility20=volatility,
                                    prior_members=members.sum(axis=1), quoted_members=returns.where(members).count(axis=1),
                                    **weights)).reindex(days)
    return (-ranks).reindex(days), {name: weight.reindex(days) for name, weight in weights.items()}, diagnostic


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--split', choices=('train', 'validation', 'continuous'), default='train')
    parser.add_argument('--rule', choices=tuple(rule.name for rule in RULES), nargs='+')
    args = parser.parse_args()
    if args.split != 'train' and not args.rule:
        parser.error('non-training evaluation requires explicit frozen --rule choices')
    root = args.root
    cache = root / 'supplemented_completed_view_2020'
    years = range(MIN_YEAR, {'train': 2023, 'validation': 2024, 'continuous': 2026}[args.split])
    panel = load_panel(cache, years)
    reference = read_reference(root / 'daily_reference', years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspended = set(reference.loc[reference.trading.eq(0), ['day', 'code']].itertuples(index=False, name=None))
    score, weights, diagnostic = features(panel)
    event_path = root / 'distribution_candidates_v25_reviewed.json'
    notice_names = ('distribution_notices', 'distribution_notices_wide', 'distribution_notices_wide_000899',
                    'distribution_notices_traded', 'distribution_notices_possible', 'distribution_notices_v25',
                    'distribution_notices_v25_probe_bare', 'distribution_notices_v25_missing_title')
    events = load_distributions(event_path, [root / name for name in notice_names], reference)
    split = {args.split: {'train': (20200101, 20221231), 'validation': (20230101, 20231231),
                          'continuous': (20200101, 20251231)}[args.split]}
    args.output.mkdir(parents=True, exist_ok=True)
    diagnostic.to_csv(args.output / f'{args.split}_volatility_weights.csv', index_label='day')
    paths = [Path(__file__), Path(__file__).with_name('execution.py'),
             Path(__file__).with_name('distribution_book.py'), event_path, cache / 'view_manifest.json']
    paths += [directory / f'{year}.parquet' for directory in (cache, root / 'daily_reference') for year in years]
    sources = {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    (args.output / f'{args.split}_source_sha256.json').write_text(json.dumps(sources, indent=2), encoding='utf-8')
    for rule in RULES:
        if args.rule is not None and rule.name not in args.rule:
            continue
        run_splits(panel, {'turnover': score}, pd.Series(1., index=score.index), [rule], split,
                   100_000, args.output / rule.name, args.split, suspended,
                   distribution_events=events, target_exposure=weights[rule.name])


if __name__ == '__main__':
    main()
