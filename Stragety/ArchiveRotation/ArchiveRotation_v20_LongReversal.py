"""Offline research: long-horizon reversal inside the low-turnover universe.

Preliminary execution diagnostic (not a live or complete after-tax backtest):
    python -m Stragety.ArchiveRotation.ArchiveRotation_v20_LongReversal --cache output/analysis/archive_rotation/minute_cache --supplement output/analysis/archive_rotation/supplemented_2020 --daily-reference output/analysis/archive_rotation/daily_reference --output output/analysis/archive_rotation/v20 --split train

Use 2020+ data, 120 complete reference returns, price >=CNY 3, non-ST,
positive inferred float size and 20-session median turnover >=CNY 5m.
Within the lowest-turnover 30%, compare turnover control, weakest prior
100-session return skipping the latest 20, and the same reversal ranking
requiring a positive latest 20-session return. Hold 12 stocks, review every
five sessions, retain rank 36, refill and trim toward equal weights daily.
Next-session 09:32 sells/09:33 buys obey T+1, fees and minute capacity.
Account corporate actions/taxes remain unsettled; diagnostics cannot prove
the requested net-return target. See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR, validate_days
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


RULES = (
    Rule('reversal_control', 'control', 12, 5, 0, retention_rank=36,
         replenish=True, trim_excess_fraction=0.),
    Rule('reversal_prior100', 'reversal', 12, 5, 0, retention_rank=36,
         replenish=True, trim_excess_fraction=0.),
    Rule('reversal_recovered100', 'recovered', 12, 5, 0, retention_rank=36,
         replenish=True, trim_excess_fraction=0.),
)


def signals(panel):
    validate_days(panel.day)
    active = panel.loc[panel.trading.eq(1) & panel.execution_preclose.gt(0)]
    data = {key: active.pivot(index='day', columns='code', values=key)
            for key in ('close', 'execution_preclose', 'risk_warning',
                        'turnover_proxy', 'float_value_proxy')}
    logs = np.log(data['close'] / data['execution_preclose'])
    turnover = data['turnover_proxy'].rolling(20).median()
    size = data['float_value_proxy'].rolling(20, min_periods=15).median()
    eligible = (logs.rolling(120).count().eq(120) & data['close'].ge(3)
                & data['risk_warning'].eq(0) & turnover.ge(50_000) & size.gt(0))
    turnover_rank = turnover.where(eligible).rank(axis=1, pct=True)
    pool = eligible & turnover_rank.le(.30)
    prior = logs.rolling(100).sum().shift(20)
    recent = logs.rolling(20).sum()
    days = pd.Index(sorted(panel.day.unique()))
    scores = {'control': -turnover_rank.where(pool), 'reversal': -prior.where(pool),
              'recovered': -prior.where(pool & recent.gt(0))}
    return {name: frame.reindex(days) for name, frame in scores.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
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
    scores = signals(panel)
    days = next(iter(scores.values())).index
    split = {args.split: (20200101, 20221231) if args.split == 'train'
             else (20230101, 20231231)}
    rules = [rule for rule in RULES if args.rule is None or rule.name in args.rule]
    run_splits(panel, scores, pd.Series(1., index=days), rules, split, 100_000,
               args.output, args.split, suspended)
    path = args.output / f'{args.split}.json'
    results = json.loads(path.read_text(encoding='utf-8'))
    for result in results:
        result['return_basis'] = 'preliminary_raw_price_corporate_actions_and_taxes_unsettled'
        result['taxes_settled'] = False
        result['after_tax_performance_verified'] = False
    path.write_text(json.dumps(results, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
