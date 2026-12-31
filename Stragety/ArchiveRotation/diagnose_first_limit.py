"""Offline first-limit continuation screen, not an annualized strategy backtest.

    python -m Stragety.ArchiveRotation.diagnose_first_limit --cache output/analysis/archive_rotation/minute_cache --supplement output/analysis/archive_rotation/supplemented_completed_view_2020 --daily-reference output/analysis/archive_rotation/daily_reference --output output/analysis/archive_rotation/first_limit_train.json

Only 2020-2022 main-board data; require 60 complete closes, non-ST, price
>=CNY 5 and 20-session median turnover >=CNY 10m. A close equals the rounded
10% upper limit. First: no such close in the prior 20 sessions; repeat:
at least one. Enter next-session 09:33, try exiting five sessions later
at 09:32, keep no-fill cash and mark unsold shares at the endpoint. Fixed
CNY 100000/12 per event, actual lots/capacity/fees and 10bp slippage.
Unknown held minutes/reference changes remain unresolved. Corporate cash,
share distributions and dividend tax are not settled. No live command.
See StrategicResearchDirectionsAndEffectivenessRecords.md.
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
    if not panel.code.str.startswith(('sh60', 'sz00')).all():
        raise ValueError('the 10% event definition requires main-board stocks')
    active = panel.loc[panel.trading.eq(1)]
    data = {key: active.pivot(index='day', columns='code', values=key)
            for key in ('close', 'risk_warning', 'turnover_proxy', 'execution_preclose')}
    close = data['close']
    prior = data['execution_preclose']
    upper = np.floor(prior * 1.10 * 100 + .500000001) / 100
    closed = close.sub(upper).abs().lt(.005) & prior.gt(0) & data['risk_warning'].eq(0)
    prior_limits = closed.shift(1).rolling(20).sum()
    eligible = (close.rolling(60).count().eq(60) & close.ge(5)
                & data['risk_warning'].eq(0) & data['turnover_proxy'].rolling(20).median().ge(100_000))
    days = pd.Index(sorted(panel.day.unique()), name='day')
    return {name: (eligible & closed & condition).reindex(days, fill_value=False)
            for name, condition in (('first', prior_limits.eq(0)), ('repeat', prior_limits.gt(0)))}


def summarize(labels, selected, counts):
    frame = pd.DataFrame(labels, index=selected.index, columns=selected.columns)
    daily = frame.mean(axis=1).dropna()
    coverage = counts['finite_labels'] / counts['mature_decisions'] if counts['mature_decisions'] else 0.
    return dict(signal_days=len(daily), daily_equal_weight_event_mean=float(daily.mean()) if len(daily) else None,
                mean_event_return_by_signal_year={str(year): float(values.mean())
                    for year, values in daily.groupby(daily.index // 10000)},
                finite_decision_fraction=coverage, outcomes=counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--supplement', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    years = range(2020, 2023)
    panel = load_panel(args.cache, years, args.supplement)
    reference = read_reference(args.daily_reference, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    selected = selections(panel)
    reports = {}
    for name, mask in selected.items():
        labels, counts = marked_labels(panel, reference, mask, holding=5)
        reports[name] = summarize(labels, mask, counts)
        print(name, json.dumps(reports[name]), flush=True)
    first = reports['first']
    repeat = reports['repeat']
    screen_passed = (first['finite_decision_fraction'] >= .95 and repeat['finite_decision_fraction'] >= .95
                     and all(first['mean_event_return_by_signal_year'].get(str(year), -1) > 0
                             for year in years)
                     and first['daily_equal_weight_event_mean'] is not None
                     and repeat['daily_equal_weight_event_mean'] is not None
                     and first['daily_equal_weight_event_mean'] > repeat['daily_equal_weight_event_mean'])
    paths = [Path(__file__), Path(__file__).with_name('execution_labels.py'),
             Path(__file__).with_name('execution.py'), args.supplement / 'view_manifest.json']
    result = dict(start=20200101, end=20221231, holding_sessions=5, reports=reports,
                  screen_passed=screen_passed, portfolio_backtest=False,
                  after_tax_performance_verified=False,
                  source_sha256={str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
