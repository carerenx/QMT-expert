"""Diagnose how exchange reference changes affect raw-price holding returns.

This reports a reference-neutral price bridge, not settled dividend or share
entitlements. Daily reference corrections and corporate actions remain
unidentified until supported by an event record.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR
from Stragety.ArchiveRotation.execution import load_panel
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


def reference_bridge(reference):
    reference = reference.sort_values(['code', 'day']).copy()
    previous = reference.groupby('code').daily_ref_close.shift()
    scale = previous / reference.execution_preclose
    valid = scale.gt(0) & np.isfinite(scale)
    reference['reference_change'] = valid & (scale - 1).abs().gt(.001)
    reference['scale'] = scale.where(valid, 1.)
    reference['bridge'] = reference.groupby('code').scale.cumprod()
    return reference


def study(panel):
    keys = ['open_933', 'open_932', 'volume_931', 'volume_932', 'execution_preclose',
            'risk_warning', 'trading', 'bridge', 'daily_ref_close', 'turnover_proxy']
    wide = {key: panel.pivot(index='day', columns='code', values=key) for key in keys}
    close = wide['daily_ref_close']
    reference = wide['execution_preclose']
    daily_return = np.log1p((close / reference - 1).clip(-.10, .10))
    momentum = daily_return.rolling(60).sum()
    liquid = wide['turnover_proxy'].rolling(20).median().ge(100_000)
    eligible = liquid & momentum.notna() & close.ge(5) & wide['risk_warning'].eq(0)
    trend_rank = momentum.where(eligible).rank(axis=1, pct=True)
    turn_rank = wide['turnover_proxy'].rolling(20).median().where(eligible).rank(axis=1, pct=True)
    short_rank = daily_return.rolling(5).sum().where(eligible).rank(axis=1, pct=True)
    volatility_rank = daily_return.rolling(20).std().where(eligible).rank(axis=1, pct=True)
    selections = {
        'liquid_pool': eligible, 'top_trend': trend_rank.ge(.9), 'low_turnover': turn_rank.le(.1),
        'low_turnover_pullback': turn_rank.le(.2) & short_rank.le(.2),
        'low_turnover_uptrend': turn_rank.le(.2) & momentum.gt(0),
        'low_turnover_low_vol': turn_rank.le(.2) & volatility_rank.le(.3),
        'low_turnover_high_vol': turn_rank.le(.2) & volatility_rank.ge(.7),
    }
    entry = wide['open_933'].where(
        wide['trading'].eq(1) & wide['volume_932'].ge(50)
        & (wide['open_933'] / reference - 1).abs().lt(.048)).shift(-1)
    sale = wide['open_932'].where(
        wide['trading'].eq(1) & wide['volume_931'].ge(50)
        & (wide['open_932'] / reference - 1).abs().lt(.048))
    rows = []
    for period in (5, 20, 40):
        nominal = sale.shift(-period - 1) / entry - 1
        multiplier = wide['bridge'].shift(-period - 1) / wide['bridge'].shift(-1)
        neutral = (nominal + 1) * multiplier - 1
        # Purge the last holding period from each calendar-year evaluation.
        for year in (2020, 2021, 2022, 2023):
            days = close.index[close.index // 10000 == year]
            days = days[:-period - 1]
            for name, signal in selections.items():
                raw = nominal.where(signal).loc[days]
                adjusted = neutral.where(signal).loc[days]
                mean_raw = raw.mean(axis=1).dropna()
                mean_adjusted = adjusted.mean(axis=1).reindex(mean_raw.index)
                rows.append(dict(year=year, sessions=period, signal=name,
                                 dates=len(mean_raw), matched_pairs=int(raw.count().sum()),
                                 nominal_net_40bp=float(mean_raw.mean() - .004),
                                 bridged_net_40bp=float(mean_adjusted.mean() - .004),
                                 change=float((mean_adjusted - mean_raw).mean())))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    years = range(MIN_YEAR, 2024)
    reference = reference_bridge(read_reference(args.daily_reference, years))
    changed = reference.loc[reference.reference_change, ['day', 'code', 'scale']]
    fields = ['day', 'code', 'open_932', 'open_933', 'volume_931', 'volume_932', 'turnover_proxy']
    panel = load_panel(args.cache, years, args.supplement, fields)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    rows = study(panel)
    args.output.mkdir(parents=True, exist_ok=True)
    changed.to_csv(args.output / 'reference_changes.csv', index=False)
    (args.output / 'holding_return_audit.json').write_text(
        json.dumps(rows, indent=2), encoding='utf-8')
    for row in rows:
        if row['sessions'] == 20:
            print(row['year'], row['signal'], f"raw={row['nominal_net_40bp']:+.3%}",
                  f"reference_bridge={row['bridged_net_40bp']:+.3%}",
                  f"delta={row['change']:+.3%}", flush=True)


if __name__ == '__main__':
    main()
