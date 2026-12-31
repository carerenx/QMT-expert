"""Test small float-size ranking with an independently observed trading status.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v05_FloatSizeRegime --cache output/analysis/archive_rotation/minute_cache --daily-reference output/analysis/archive_rotation/daily_reference --output output/analysis/archive_rotation/v05

Rank 12 stocks by inferred float value and rebalance every 20 sessions.
Exclude ST, closes below CNY 5 and median turnover below CNY 5 million.
Risk-gated variants exit when 10-day average breadth is below 48%.
Trades use the local minute archive and T+1 cash ledger.
See StrategicResearchDirectionsAndEffectivenessRecords.md for evidence.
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
    Rule('float_size_20', 'size', 12, 20, 0),
    Rule('float_size_regime_20', 'size', 12, 20, .48, daily_gate=True),
    Rule('float_size_vol_regime_20', 'size_vol', 12, 20, .48, daily_gate=True),
)


def signal_inputs(panel):
    available = panel.trading.eq(1) & panel.execution_preclose.gt(0)
    verified = panel.loc[available].copy()
    fields = ('close', 'execution_preclose', 'risk_warning', 'turnover_proxy', 'float_value_proxy')
    data = {key: verified.pivot(index='day', columns='code', values=key) for key in fields}
    close = data['close']
    current = (close / data['execution_preclose'] - 1).clip(-.10, .10)
    trend = np.log1p(current).rolling(60).sum()
    traded_value = data['turnover_proxy'].rolling(20).median()
    breadth = (trend > 0).where(trend.notna() & (traded_value >= 100_000)).mean(axis=1)
    strength = breadth.rolling(10).mean()
    float_size = data['float_value_proxy'].rolling(20, min_periods=15).median()
    eligible = trend.notna() & (close >= 5) & (traded_value >= 50_000) & data['risk_warning'].eq(0)
    size = float_size.where(eligible).rank(axis=1, pct=True)
    variance = current.rolling(20).std().where(eligible).rank(axis=1, pct=True)
    return {'size': -size, 'size_vol': -(size + variance) / 2}, strength


def audit_reference(panel, reference, start, end):
    segment = panel.loc[panel.day.between(start, end)]
    paired = segment.trading.notna()
    active = paired & segment.trading.eq(1)
    tick = (segment.close - segment.daily_ref_close).abs().le(.011)
    active_universe = reference.loc[reference.day.between(start, end) & reference.trading.eq(1)]
    return dict(rows=len(segment), paired=int(paired.sum()), active_reference=int(active.sum()),
                active_close_matches_tick=int((active & tick).sum()),
                active_reference_price=int((active & segment.execution_preclose.gt(0)).sum()),
                reference_active_rows=len(active_universe),
                reference_active_rows_without_minutes=int(len(active_universe) - active.sum()),
                archived_ST_days=int((active & segment.risk_warning.eq(1)).sum()),
                flagged_suspension_despite_minute_volume=int((paired & segment.trading.eq(0)).sum()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    args = parser.parse_args()
    years = range(MIN_YEAR, 2024)
    stage = 'development'
    splits = {'train': (20200101, 20221231), 'validation': (20230101, 20231231)}
    panel = load_panel(args.cache, years, args.supplement)
    refs = read_reference(args.daily_reference, years)
    panel = panel.merge(refs, on=['day', 'code'], how='left', validate='one_to_one')
    scores, breadth = signal_inputs(panel)
    # Maintain one calendar, including sessions when no daily reference passed.
    days = pd.Index(sorted(panel.day.unique()))
    scores = {key: value.reindex(days) for key, value in scores.items()}
    breadth = breadth.reindex(days)
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspensions = set(refs.loc[refs.trading.eq(0), ['day', 'code']].itertuples(index=False, name=None))
    run_splits(panel, scores, breadth, RULES, splits, 100_000, args.output, stage, suspensions)
    audit = {name: audit_reference(panel, refs, start, end) for name, (start, end) in splits.items()}
    (args.output / f'{stage}_reference_audit.json').write_text(json.dumps(audit, indent=2), encoding='utf-8')
    print(json.dumps(audit), flush=True)


if __name__ == '__main__':
    main()
