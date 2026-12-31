"""Measure executable returns after an opening liquidity shock or recovery."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.diagnose_candidates import audited_open
from Stragety.ArchiveRotation.date_scope import MIN_YEAR
from Stragety.ArchiveRotation.execution import load_panel


def run(cache, stage):
    if stage == 'train':
        years = range(MIN_YEAR, 2023)
        start, end = 20200102, 20221230
    else:
        years = (2022, 2023)
        start, end = 20230103, 20231229
    fields = ['day', 'code', 'close', 'open_931', 'open_932', 'open_935', 'open_936',
              'volume_931', 'volume_932', 'volume_933', 'volume_934', 'volume_935',
              'turnover_proxy']
    panel = load_panel(cache, years, fields=fields)
    data = {key: panel.pivot(index='day', columns='code', values=key)
            for key in fields[2:]}
    close = data['close']
    previous = close.shift()
    yesterday = close.pct_change(fill_method=None).shift()
    gap = data['open_931'] / previous - 1
    drift = data['open_935'] / data['open_931'] - 1
    opening_volume = sum(data[f'volume_{minute}'] for minute in range(931, 935))
    persistent_volume = opening_volume.shift().rolling(20).median()
    surprise = opening_volume / persistent_volume.replace(0, np.nan)
    liquid = (data['turnover_proxy'].shift().rolling(20).median() >= 100_000) & (previous >= 5)
    vol_shock = liquid & (surprise >= 2)
    conditions = {
        'positive_gap_continuation': vol_shock & (gap > .01) & (drift > .005),
        'negative_gap_repair': vol_shock & (gap < -.01) & (drift > .0075),
        'positive_gap_failure': vol_shock & (gap > .01) & (drift < -.005),
        'opening_selloff': vol_shock & (gap < -.01) & (drift < -.005),
        'prior_selloff_repair': vol_shock & (yesterday < -.03) & (gap > -.01) & (drift > .0075),
        'flat_open_accumulation': vol_shock & (gap.abs() <= .005) & (drift > .01),
    }
    entry = audited_open(data['open_936'], data['volume_935'], previous)
    future_sell = audited_open(data['open_932'], data['volume_931'], previous)
    rows = []
    for horizon in (1, 5):
        gross = (future_sell.shift(-horizon) / entry - 1).loc[start:end].iloc[:-horizon]
        baseline = gross.where(liquid).mean(axis=1)
        for name, condition in conditions.items():
            outcome = gross.where(condition)
            mean_by_day = outcome.mean(axis=1).dropna()
            if mean_by_day.empty:
                continue
            rows.append(dict(stage=stage, signal=name, sessions=horizon,
                             signal_dates=len(mean_by_day),
                             matches=int(outcome.count().sum()),
                             selections=int(condition.loc[gross.index].sum().sum()),
                             net_40bp=float(mean_by_day.mean() - .004),
                             relative=float((mean_by_day - baseline).mean()),
                             yearly_net_40bp={str(year): float(values.mean() - .004) for year, values
                                            in mean_by_day.groupby(mean_by_day.index // 10000)}))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', choices=('train', 'validation'), required=True)
    args = parser.parse_args()
    results = run(args.cache, args.stage)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2), encoding='utf-8')
    for row in results:
        print(row['signal'], row['sessions'], row['signal_dates'], f"net={row['net_40bp']:+.3%}",
              f"relative={row['relative']:+.3%}")


if __name__ == '__main__':
    main()
