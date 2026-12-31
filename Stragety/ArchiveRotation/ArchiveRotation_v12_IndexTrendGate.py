"""Test index trend gates on the frozen low-turnover retention mechanism.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v12_IndexTrendGate --cache output/analysis/archive_rotation/minute_cache --daily-reference output/analysis/archive_rotation/daily_reference --index-archive PATH --output output/analysis/archive_rotation/v12

Use the same 3-yuan price, 5-million turnover floor, 12 positions, rank-36
retention and daily refill as v11. Compare no gate with CSI1000 close above
MA20 or MA60. A further control exits after a 10% decline from its 60-day high.
Decisions use completed sessions, orders execute next session.
See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

import argparse
from pathlib import Path

import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.index_history import read_index_close
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


RULES = (
    Rule('turnover_ungated', 'turnover', 12, 5, 0, retention_rank=36, replenish=True),
    Rule('turnover_ma20', 'turnover', 12, 5, .5, daily_gate=True, retention_rank=36, replenish=True),
    Rule('turnover_ma60', 'turnover', 12, 5, .5, daily_gate=True, retention_rank=36, replenish=True),
    Rule('turnover_drawdown10', 'turnover', 12, 5, .5, daily_gate=True, retention_rank=36, replenish=True),
)


def scores_for(panel):
    active = panel.loc[panel.trading.eq(1)]
    data = {key: active.pivot(index='day', columns='code', values=key)
            for key in ('close', 'risk_warning', 'turnover_proxy', 'float_value_proxy')}
    value = data['turnover_proxy'].rolling(20).median()
    size = data['float_value_proxy'].rolling(20, min_periods=15).median()
    eligible = (data['close'].rolling(60).count().ge(60) & data['close'].ge(3)
                & data['risk_warning'].eq(0) & value.ge(50_000) & size.gt(0))
    return (-value.where(eligible).rank(axis=1, pct=True)).reindex(sorted(panel.day.unique()))


def trend_gate(close, window):
    return close.gt(close.rolling(window, min_periods=window).mean()).astype(float)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    parser.add_argument('--index-archive', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', choices=('development', 'assessment'), default='development')
    parser.add_argument('--rule', choices=tuple(rule.name for rule in RULES))
    args = parser.parse_args()
    years = range(MIN_YEAR, 2024 if args.stage == 'development' else 2026)
    panel = load_panel(args.cache, years, args.supplement)
    reference = read_reference(args.daily_reference, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspended = set(reference.loc[reference.trading.eq(0), ['day', 'code']]
                    .itertuples(index=False, name=None))
    score = scores_for(panel)
    index = read_index_close(args.index_archive, years, score.index, symbol='000852')
    gates = {'turnover_ungated': pd.Series(1., index=score.index),
             'turnover_ma20': trend_gate(index, 20), 'turnover_ma60': trend_gate(index, 60),
             'turnover_drawdown10': index.ge(index.rolling(60).max() * .90).astype(float)}
    splits = ({'train': (20200101, 20221231), 'validation': (20230101, 20231231)}
              if args.stage == 'development' else {'followup': (20240101, 20251231)})
    # Each gate has a different exposure series. Preserve every result in its
    # own directory so the common runner cannot overwrite the other rules.
    for rule in RULES:
        if args.rule is not None and args.rule != rule.name:
            continue
        output = args.output / rule.name
        run_splits(panel, {'turnover': score}, gates[rule.name], [rule], splits, 100_000,
                   output, args.stage, suspended)
        gates[rule.name].rename('risk_on').to_csv(output / 'index_gate.csv')


if __name__ == '__main__':
    main()
