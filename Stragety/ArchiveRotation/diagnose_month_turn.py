"""Offline fixed month-turn screen; no live trading or annualized claim.

    python -m Stragety.ArchiveRotation.diagnose_month_turn --root output/analysis/archive_rotation --output output/analysis/archive_rotation/month_turn_train.json

2020-2022 main-board data only. At prior close: non-ST,60 complete closes,
price>=5,median20 turnover>=CNY10m,bottom30% eligible median turnover.
Enter last monthly trading session09:33; attempt exit four sessions later
09:32 (next month's fourth session). Compare other entry dates, same pool,
fixed holding4,CNY100000/12 event budget,10bp slip,fees/lots/2% capacity.
Unknown rights/minutes remain unknown; no-entry cash and unsold shares kept.
Calendar dates only, no future price selection; historical calendar publication
not yet audited. See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import validate_days
from Stragety.ArchiveRotation.execution import load_panel
from Stragety.ArchiveRotation.execution_labels import marked_labels
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


def selections(panel):
    validate_days(panel.day)
    days = pd.Index(sorted(panel.day.unique()), name='day')
    active = panel.loc[panel.trading.eq(1)]
    data = {key: active.pivot(index='day', columns='code', values=key).reindex(days)
            for key in ('close', 'risk_warning', 'turnover_proxy')}
    turnover = data['turnover_proxy'].rolling(20).median()
    eligible = (data['close'].rolling(60).count().eq(60) & data['close'].ge(5)
                & data['risk_warning'].eq(0) & turnover.ge(100_000))
    low = eligible & turnover.where(eligible).rank(axis=1, pct=True).le(.30)
    # The last observation of each calendar month is a date, never a price
    # forecast. The CLI restricts inputs to complete calendar years.
    last_days = pd.Series(days, index=days).groupby(days // 100).last()
    entry_flag = pd.Series(days.isin(last_days), index=days)
    decision_flag = entry_flag.shift(-1, fill_value=False)
    return low, decision_flag


def summarize(labels, selected, flags):
    frame = pd.DataFrame(labels, index=selected.index, columns=selected.columns)
    mature = pd.Series(np.arange(len(selected)) + 5 < len(selected), index=selected.index)
    reports = {}
    for name, chosen in (('month_turn', flags), ('other_dates', ~flags)):
        observed = chosen & mature
        sample = frame.loc[observed]
        daily = sample.mean(axis=1).dropna()
        entry_days = pd.Series(selected.index, index=selected.index).shift(-1).loc[daily.index].astype(int)
        years = entry_days // 10000
        total = int(selected.loc[observed].to_numpy().sum())
        finite = int(np.isfinite(sample.to_numpy()).sum())
        reports[name] = dict(mature_decisions=total, finite_labels=finite,
                             finite_fraction=finite / total if total else 0., signal_days=len(daily),
                             daily_equal_weight_mean=float(daily.mean()) if len(daily) else None,
                             yearly_means={str(year): float(group.mean()) for year, group in daily.groupby(years)},
                             yearly_dates={str(year): len(group) for year, group in daily.groupby(years)},
                             daily_means={str(int(entry_days.at[day])): float(value) for day, value in daily.items()})
    signal = reports['month_turn']
    control = reports['other_dates']
    passed = (min(signal['finite_fraction'], control['finite_fraction']) >= .95
              and signal['signal_days'] >= 30
              and all(signal['yearly_dates'].get(str(year), 0) >= 8
                      and signal['yearly_means'].get(str(year), -1) > 0 for year in (2020, 2021, 2022))
              and signal['daily_equal_weight_mean'] is not None
              and control['daily_equal_weight_mean'] is not None
              and signal['daily_equal_weight_mean'] > max(0, control['daily_equal_weight_mean']))
    return reports, passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('preserve prior outputs')
    cache = args.root / 'supplemented_completed_view_2020'
    reference_path = args.root / 'daily_reference'
    years = (2020, 2021, 2022)
    panel = load_panel(cache, years)
    reference = read_reference(reference_path, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    low, flags = selections(panel)
    labels, counts = marked_labels(panel, reference, low, holding=4)
    reports, passed = summarize(labels, low, flags)
    sources = [Path(__file__), Path(__file__).with_name('execution_labels.py'),
               Path(__file__).with_name('execution.py'), cache / 'view_manifest.json']
    sources += [directory / f'{year}.parquet' for directory in (cache, reference_path) for year in years]
    payload = dict(start=20200101, end=20221231, holding_sessions=4, reports=reports,
                   outcomes=counts, screen_passed=passed, portfolio_backtest=False,
                   calendar_publication_history_verified=False, after_tax_performance_verified=False,
                   source_sha256={str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in sources})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding='utf-8')
    print(json.dumps({name: {key: value for key, value in report.items() if key != 'daily_means'}
                      for name, report in reports.items()}, indent=2), flush=True)
    print('screen_passed', passed, flush=True)


if __name__ == '__main__':
    main()
