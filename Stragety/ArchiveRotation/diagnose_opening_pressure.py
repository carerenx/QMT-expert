"""Offline fixed opening-volume pressure screen, not an annualized strategy.

    output/analysis/archive_rotation/ml_env/Scripts/python.exe -m Stragety.ArchiveRotation.diagnose_opening_pressure --root output/analysis/archive_rotation --output output/analysis/archive_rotation/opening_pressure_train.json

Only2020-2022. For minutes09:31-09:39, sign(next minute open/current
minute open-1)*current volume; sum divided by those nine minutes' volume.
This OHLCV proxy is NOT observed buyer/seller initiated flow. Use its five
complete-session mean, highest20% within bottom30% median20-turnover stocks.
Control: same pool and pressure availability. Non-ST, price>=3, median20
turnover>=CNY5m, positive float size,60 complete closes. Fixed next09:33 entry,
five sessions later09:32 attempted exit, CNY100000/12 per independent event,
actual lots/capacity/fees,10bp slippage; no entry keeps cash, unsold marked.
Unknown held minutes/reference changes unresolved. No cash/share/tax
settlement or portfolio CAGR claim. See the strategy research record.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import validate_days
from Stragety.ArchiveRotation.execution import EXECUTION_FIELDS, load_panel
from Stragety.ArchiveRotation.execution_labels import marked_labels
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


def opening_pressure(panel):
    validate_days(panel.day)
    weighted = pd.Series(0., index=panel.index)
    volume = pd.Series(0., index=panel.index)
    valid = pd.Series(True, index=panel.index)
    for minute in range(931, 940):
        current = panel[f'open_{minute}']
        following = panel[f'open_{minute + 1}']
        shares = panel[f'volume_{minute}']
        valid &= (current.gt(0) & following.gt(0) & shares.ge(0)
                  & np.isfinite(current) & np.isfinite(following) & np.isfinite(shares))
        weighted += np.sign(following - current) * shares
        volume += shares
    return weighted.div(volume.where(volume.gt(0))).where(valid)


def selections(panel):
    validate_days(panel.day)
    if not panel.code.str.startswith(('sh60', 'sz00')).all():
        raise ValueError('this fixed study uses only main-board stocks')
    active = panel.loc[panel.trading.eq(1)].copy()
    active['pressure'] = opening_pressure(active)
    keys = ('close', 'risk_warning', 'turnover_proxy', 'float_value_proxy', 'pressure')
    data = {key: active.pivot(index='day', columns='code', values=key) for key in keys}
    pressure = data['pressure'].rolling(5).mean()
    turnover = data['turnover_proxy'].rolling(20).median()
    size = data['float_value_proxy'].rolling(20, min_periods=15).median()
    eligible = (data['close'].rolling(60).count().ge(60) & data['close'].ge(3)
                & data['risk_warning'].eq(0) & turnover.ge(50_000) & size.gt(0))
    pool = eligible & turnover.where(eligible).rank(axis=1, pct=True).le(.30) & pressure.notna()
    rank = pressure.where(pool).rank(axis=1, pct=True)
    days = pd.Index(sorted(panel.day.unique()), name='day')
    masks = dict(low_turnover_control=pool, opening_pressure_high=pool & rank.gt(.80))
    return {name: mask.reindex(days, fill_value=False) for name, mask in masks.items()}, pressure


def summarize(labels, mask, counts):
    values = pd.DataFrame(labels, index=mask.index, columns=mask.columns).mean(axis=1).dropna()
    return dict(selected_events=int(mask.to_numpy().sum()), signal_days=len(values), outcomes=counts,
                finite_fraction=counts['finite_labels'] / counts['mature_decisions'] if counts['mature_decisions'] else 0.,
                daily_equal_weight_mean=float(values.mean()) if len(values) else None,
                yearly_daily_means={str(year): float(part.mean()) for year, part in values.groupby(values.index // 10000)},
                daily_means={str(day): float(value) for day, value in values.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('preserve prior results; choose a fresh output')
    cache = args.root / 'supplemented_completed_view_2020'
    years = (2020, 2021, 2022)
    fields = ['day', 'code', 'open', 'high', 'low', 'close', 'turnover_proxy', *EXECUTION_FIELDS]
    fields += [f'open_{minute}' for minute in range(931, 941)]
    fields += [f'volume_{minute}' for minute in range(931, 940)]
    panel = load_panel(cache, years, fields=list(dict.fromkeys(fields)))
    reference_path = args.root / 'daily_reference'
    reference = read_reference(reference_path, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    masks, _ = selections(panel)
    reports = {}
    for name, mask in masks.items():
        labels, counts = marked_labels(panel, reference, mask, holding=5)
        reports[name] = summarize(labels, mask, counts)
        print(name, json.dumps({k: v for k, v in reports[name].items() if k != 'daily_means'}), flush=True)
    control = reports['low_turnover_control']
    signal = reports['opening_pressure_high']
    paired = {day: value - control['daily_means'][day] for day, value in signal['daily_means'].items()
              if day in control['daily_means']}
    paired_mean = float(np.mean(list(paired.values()))) if paired else None
    passed = (min(control['finite_fraction'], signal['finite_fraction']) >= .95
              and signal['signal_days'] >= 100 and signal['daily_equal_weight_mean'] is not None
              and signal['daily_equal_weight_mean'] > 0 and paired_mean is not None and paired_mean > 0
              and all(signal['yearly_daily_means'].get(str(year), -1) > 0 for year in years))
    paths = [Path(__file__), Path(__file__).with_name('execution.py'), Path(__file__).with_name('execution_labels.py'),
             Path(__file__).with_name('date_scope.py'), cache / 'view_manifest.json']
    paths += [directory / f'{year}.parquet' for directory in (cache, reference_path) for year in years]
    result = dict(start=20200101, end=20221231, holding_sessions=5, reports=reports,
                  paired_signal_minus_control_daily_mean=paired_mean, screen_passed=passed,
                  portfolio_backtest=False, independent_accounts_compete_for_capital=False,
                  after_tax_performance_verified=False,
                  source_sha256={str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
