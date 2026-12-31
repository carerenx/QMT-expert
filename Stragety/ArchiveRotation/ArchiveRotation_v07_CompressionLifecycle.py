"""Test separate entry and exit rules for volatility-compressed uptrends.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v07_CompressionLifecycle --cache output/analysis/archive_rotation/minute_cache --daily-reference output/analysis/archive_rotation/daily_reference --output output/analysis/archive_rotation/v07

Rank up to 12 stocks whose 5-day range is below 75% of their prior 20-day
range. Compare 10-day replacement with holding until a 2.5-ATR decline from
the trailing 20-session high or 40 sessions elapsed. Decisions use completed
sessions, with next-session minute fills and an optional 48% market breadth
gate. See the research record for the validation protocol.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR
from Stragety.ArchiveRotation.execution import ExitPlan, Rule, load_panel, run_splits
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


RULES = (
    Rule('compression_replace', 'entry', 12, 10, 0),
    Rule('compression_hold', 'entry', 12, 10, 0),
    Rule('compression_hold_breadth', 'entry', 12, 10, .48, daily_gate=True),
    Rule('compression_hold_cooldown', 'entry', 12, 10, 0),
)


def signals(panel):
    active = panel.loc[panel.trading.eq(1) & panel.execution_preclose.gt(0)]
    wide = {field: active.pivot(index='day', columns='code', values=field)
            for field in ('close', 'high', 'low', 'execution_preclose', 'risk_warning', 'turnover_proxy')}
    prior = wide['execution_preclose']
    close = wide['close']
    high = wide['high']
    low = wide['low']
    returns = np.log1p((close / prior - 1).clip(-.10, .10))
    strength = returns.rolling(60).sum()
    liquid = wide['turnover_proxy'].rolling(20).median().ge(100_000)
    breadth = (strength > 0).where(liquid & strength.notna()).mean(axis=1).rolling(10).mean()
    daily_range = (high - low) / prior
    compressed = daily_range.rolling(5).mean() / daily_range.shift(5).rolling(20).mean()
    true_range = ((high.where(high >= prior, prior) - low.where(low <= prior, prior))
                  / prior).where(close.notna())
    atr = true_range.rolling(20).mean()
    adjusted_index = returns.fillna(0).cumsum()
    decline = (adjusted_index.rolling(20).max() - adjusted_index).where(close.notna())
    due = (decline >= 2.5 * atr) & atr.gt(0)
    eligible = (strength > 0) & liquid & close.ge(5) & wide['risk_warning'].eq(0)
    score = (-compressed).where(eligible & compressed.lt(.75) & ~due)
    days = pd.Index(sorted(panel.day.unique()))
    return score.reindex(days), breadth.reindex(days), due.reindex(days)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    years = range(MIN_YEAR, 2024)
    panel = load_panel(args.cache, years, args.supplement)
    reference = read_reference(args.daily_reference, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspensions = set(reference.loc[reference.trading.eq(0), ['day', 'code']]
                      .itertuples(index=False, name=None))
    score, breadth, due = signals(panel)
    plans = {rule.name: ExitPlan(due, 40) for rule in RULES[1:]}
    plans['compression_hold_cooldown'] = ExitPlan(due, 40, cooldown_sessions=10)
    splits = {'train': (20200101, 20221231), 'validation': (20230101, 20231231)}
    run_splits(panel, {'entry': score}, breadth, RULES, splits, 100_000, args.output,
               'development', suspensions, plans)


if __name__ == '__main__':
    main()
