"""Fixed five-day residual-reversal screen, not an annualized strategy.

    python -m Stragety.ArchiveRotation.diagnose_residual_reversal --root output/analysis/archive_rotation --output output/analysis/archive_rotation/residual_reversal_train.json

Only 2020-2022 minute-derived prices and historical daily references. Estimate
60-session stock/market log-return beta BEFORE the recent five-session window;
subtract beta*market five-session move from the stock move. Bottom residual
decile within bottom30% median20-turnover stocks, negative residual required.
Control is the same low-turnover universe with identical 65-return warmup.
Non-ST, price>=5, median20 turnover>=CNY10m. Next09:33 entry, five sessions
later09:32 exit, CNY100000/12 per independent event, actual lots/capacity/fees,
10bp slippage, no-entry cash, unexited shares marked. Unknown reference/held
minutes unresolved. No live command; cash/stock rights and taxes unsettled.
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
    days = pd.Index(sorted(panel.day.unique()), name='day')
    active = panel.loc[panel.trading.eq(1)]
    data = {key: active.pivot(index='day', columns='code', values=key).reindex(days)
            for key in ('close', 'execution_preclose', 'risk_warning', 'turnover_proxy')}
    returns = np.log(data['close'] / data['execution_preclose'])
    # A 2020 opening reference may quote a 2019 close; do not use that
    # return as a feature. Require a preceding observed in-scope close.
    returns = returns.where(np.isfinite(returns) & data['close'].shift().notna())
    market = returns.where(data['risk_warning'].eq(0)).median(axis=1)
    variance = market.rolling(60).var()
    beta = returns.rolling(60).cov(market).div(variance.where(variance.gt(1e-10)), axis=0).shift(5)
    residual = returns.rolling(5).sum() - beta.mul(market.rolling(5).sum(), axis=0)
    turnover = data['turnover_proxy'].rolling(20).median()
    eligible = (returns.rolling(65).count().eq(65) & beta.notna() & data['close'].ge(5)
                & data['risk_warning'].eq(0) & turnover.ge(100_000))
    low = eligible & turnover.where(eligible).rank(axis=1, pct=True).le(.30)
    score = residual.where(low).rank(axis=1, pct=True)
    return dict(low_turnover_control=low, residual_decline=low & residual.lt(0) & score.le(.10)), residual


def summarize(labels, selected, counts):
    frame = pd.DataFrame(labels, index=selected.index, columns=selected.columns)
    daily = frame.mean(axis=1).dropna()
    return dict(selected_events=int(selected.to_numpy().sum()), signal_days=len(daily), outcomes=counts,
                finite_fraction=counts['finite_labels'] / counts['mature_decisions'] if counts['mature_decisions'] else 0,
                daily_equal_weight_mean=float(daily.mean()) if len(daily) else None,
                yearly_daily_means={str(year): float(values.mean()) for year, values in daily.groupby(daily.index // 10000)},
                daily_means={str(day): float(value) for day, value in daily.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    cache = args.root / 'supplemented_completed_view_2020'
    years = (2020, 2021, 2022)
    panel = load_panel(cache, years)
    reference = read_reference(args.root / 'daily_reference', years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    masks, _ = selections(panel)
    reports = {}
    for name, mask in masks.items():
        labels, counts = marked_labels(panel, reference, mask, holding=5)
        reports[name] = summarize(labels, mask, counts)
        print(name, json.dumps({key: value for key, value in reports[name].items() if key != 'daily_means'}), flush=True)
    control = reports['low_turnover_control']
    signal = reports['residual_decline']
    paired = {day: value - control['daily_means'][day] for day, value in signal['daily_means'].items()
              if day in control['daily_means']}
    paired_mean = float(np.mean(list(paired.values()))) if paired else None
    passed = (min(control['finite_fraction'], signal['finite_fraction']) >= .95
              and signal['signal_days'] >= 100 and signal['daily_equal_weight_mean'] > 0
              and paired_mean is not None and paired_mean > 0
              and all(signal['yearly_daily_means'].get(str(year), -1) > 0 for year in years))
    paths = [Path(__file__), Path(__file__).with_name('execution_labels.py'),
             Path(__file__).with_name('execution.py'), cache / 'view_manifest.json']
    paths += [directory / f'{year}.parquet' for directory in (cache, args.root / 'daily_reference') for year in years]
    result = dict(start=20200101, end=20221231, holding_sessions=5, reports=reports,
                  paired_signal_minus_control_daily_mean=paired_mean, screen_passed=passed,
                  portfolio_backtest=False, after_tax_performance_verified=False,
                  source_sha256={str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
