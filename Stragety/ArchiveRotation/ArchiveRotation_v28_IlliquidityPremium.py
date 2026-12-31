"""Offline fixed illiquidity-proxy ranking inside low-turnover stocks.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v28_IlliquidityPremium --root output/analysis/archive_rotation --output output/analysis/archive_rotation/v28_sections --split train

Only 2020+ inputs. Non-ST, price>=3, 60 closes, median20 turnover>=CNY5m,
positive float size; bottom30% turnover pool with20 complete impact ratios.
Impact proxy: mean20(abs(close/exchange_preclose-1)/(100*turnover_proxy));
the denominator is estimated regular-session CNY turnover. Compare high
impact against absolute low-turnover ranking on the SAME pool and MA20
prior-cohort index risk gate. First in-scope return is excluded. Hold12,
retain rank36, review5 sessions, daily refill/equal-value trim. Next09:32
sells/09:33 buys obey fees, T+1, lots and actual minute capacity. Scheduled
gross corporate rights, dividend tax unsettled. No live command. Validation
requires frozen explicit --rule and separate output. See research record.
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


RULES = tuple(Rule(name, style, 12, 5, .5, daily_gate=True, retention_rank=36,
                   replenish=True, trim_excess_fraction=0.) for name, style in (
                       ('impact_control', 'control'), ('impact_high', 'impact')))


def features(panel):
    validate_days(panel.day)
    days = pd.Index(sorted(panel.day.unique()))
    active = panel.loc[panel.trading.eq(1)]
    data = {key: active.pivot(index='day', columns='code', values=key).reindex(days)
            for key in ('close', 'risk_warning', 'turnover_proxy', 'float_value_proxy', 'execution_preclose')}
    amount = data['turnover_proxy']
    median = amount.rolling(20).median()
    size = data['float_value_proxy'].rolling(20, min_periods=15).median()
    eligible = (data['close'].rolling(60).count().eq(60) & data['close'].ge(3)
                & data['risk_warning'].eq(0) & median.ge(50_000) & size.gt(0))
    ranks = median.where(eligible).rank(axis=1, pct=True)
    returns = data['close'].div(data['execution_preclose'].where(data['execution_preclose'].gt(0))) - 1
    returns = returns.where(data['close'].shift().notna() & np.isfinite(returns))
    impact = (returns.abs() / (100 * amount.where(amount.gt(0)))).rolling(20).mean()
    pool = ranks.le(.30) & impact.notna()
    scores = {'control': -ranks.where(pool), 'impact': impact.where(pool)}
    members = ranks.le(.30).shift(1, fill_value=False)
    cohort_return = returns.where(members).mean(axis=1)
    index = (1 + cohort_return).cumprod()
    gate = index.gt(index.rolling(20).mean()).astype(float)
    diagnostic = pd.DataFrame(dict(cohort_return=cohort_return, cohort_index=index, risk_on=gate,
                                    pool_size=pool.sum(axis=1), impact_pool_median=impact.where(pool).median(axis=1)))
    return scores, gate, diagnostic


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--split', choices=('train', 'validation'), default='train')
    parser.add_argument('--rule', choices=tuple(rule.name for rule in RULES), nargs='+')
    args = parser.parse_args()
    if args.split == 'validation' and not args.rule:
        parser.error('validation requires explicit frozen rules')
    if args.output.exists():
        parser.error('use a fresh output directory to preserve previous results')
    root = args.root
    cache = root / 'supplemented_completed_view_2020'
    years = range(MIN_YEAR, 2023 if args.split == 'train' else 2024)
    panel = load_panel(cache, years)
    reference = read_reference(root / 'daily_reference', years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspended = set(reference.loc[reference.trading.eq(0), ['day', 'code']].itertuples(index=False, name=None))
    scores, gate, diagnostic = features(panel)
    event_path = root / 'distribution_candidates_v28_sections.json'
    notice_names = ('distribution_notices', 'distribution_notices_wide', 'distribution_notices_wide_000899',
                    'distribution_notices_traded', 'distribution_notices_possible', 'distribution_notices_v25',
                    'distribution_notices_v25_probe_bare', 'distribution_notices_v25_missing_title',
                    'distribution_notices_v28')
    events = load_distributions(event_path, [root / name for name in notice_names], reference)
    args.output.mkdir(parents=True)
    diagnostic.to_csv(args.output / f'{args.split}_impact_diagnostic.csv', index_label='day')
    paths = [Path(__file__), Path(__file__).with_name('execution.py'),
             Path(__file__).with_name('distribution_book.py'), Path(__file__).with_name('verify_distribution_notices.py'),
             Path(__file__).with_name('parse_distribution_candidates.py'), event_path, cache / 'view_manifest.json']
    paths += [directory / f'{year}.parquet' for directory in (cache, root / 'daily_reference') for year in years]
    (args.output / f'{args.split}_source_sha256.json').write_text(json.dumps({
        str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}, indent=2), encoding='utf-8')
    split = {args.split: (20200101, 20221231) if args.split == 'train' else (20230101, 20231231)}
    rules = [rule for rule in RULES if args.rule is None or rule.name in args.rule]
    run_splits(panel, scores, gate, rules, split, 100_000, args.output, args.split,
               suspended, distribution_events=events)


if __name__ == '__main__':
    main()
