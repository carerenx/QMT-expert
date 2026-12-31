"""Test whether price trends travel to ChiNext and STAR Market stocks.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v09_GrowthBoardRotation --cache output/analysis/archive_rotation/growth_minutes_2020 --daily-reference output/analysis/archive_rotation/growth_reference_2020 --output output/analysis/archive_rotation/v09

Rank 12 liquid stocks by 60-session momentum divided by volatility,
or by a five-session pullback inside an uptrend. The gated variants exit
if smoothed market breadth falls below 48%. Rebalance every 10 sessions,
using T+1 and board-specific opening-minute simulation.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


RULES = (
    Rule('growth_momentum', 'trend', 12, 10, 0),
    Rule('growth_momentum_breadth', 'trend', 12, 10, .48, daily_gate=True),
    Rule('growth_pullback_breadth', 'pullback', 12, 10, .48, daily_gate=True),
)


def make_features(panel, price_band):
    active = panel.loc[panel.trading.eq(1) & panel.execution_preclose.gt(0)]
    wide = {name: active.pivot(index='day', columns='code', values=name)
            for name in ('close', 'execution_preclose', 'risk_warning', 'turnover_proxy')}
    close = wide['close']
    returns = (close / wide['execution_preclose'] - 1).clip(-price_band, price_band)
    log_returns = np.log1p(returns)
    strength = log_returns.rolling(60).sum()
    short = log_returns.rolling(5).sum()
    liquid = wide['turnover_proxy'].rolling(20).median().ge(100_000)
    eligible = strength.notna() & liquid & close.ge(5) & wide['risk_warning'].eq(0)
    volatility = returns.rolling(20).std().clip(lower=.015)
    breadth = (strength > 0).where(eligible).mean(axis=1).rolling(10).mean()
    scores = {'trend': strength.div(volatility).where(eligible & strength.gt(0)),
              'pullback': (-short).where(eligible & strength.gt(0) & short.lt(0))}
    index = pd.Index(sorted(panel.day.unique()))
    return {key: score.reindex(index) for key, score in scores.items()}, breadth.reindex(index)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--board', choices=('growth', 'main'), default='growth')
    args = parser.parse_args()
    years = range(MIN_YEAR, 2024)
    panel = load_panel(args.cache, years)
    prefixes = ('sh688', 'sz300', 'sz301') if args.board == 'growth' else ('sh60', 'sz00')
    if not panel.code.str.startswith(prefixes).all():
        raise ValueError(f'expected a separate {args.board} cache')
    reference = read_reference(args.daily_reference, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspended = set(reference.loc[reference.trading.eq(0), ['day', 'code']]
                    .itertuples(index=False, name=None))
    scores, breadth = make_features(panel, .20 if args.board == 'growth' else .10)
    splits = {'train': (20200101, 20221231), 'validation': (20230101, 20231231)}
    run_splits(panel, scores, breadth, RULES, splits, 100_000, args.output, 'development', suspended)
    stats = {}
    for year, group in panel.groupby(panel.day // 10000):
        matched = group.trading.eq(1) & group.execution_preclose.gt(0)
        active = reference.loc[(reference.day // 10000 == year) & reference.trading.eq(1)]
        stats[int(year)] = dict(stocks=group.code.nunique(), stock_days=len(group),
                                matched=int(matched.sum()), active_rows_missing_minutes=len(active) - int(matched.sum()))
    (args.output / 'growth_universe_audit.json').write_text(json.dumps(stats, indent=2), encoding='utf-8')
    print(json.dumps(stats), flush=True)


if __name__ == '__main__':
    main()
