"""Train-period event study of ranking signals and executable next-day spreads."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR, validate_days, validate_years


def load_features(cache, years=range(MIN_YEAR, 2023)):
    years = tuple(years)
    validate_years(years)
    fields = ['day', 'code', 'close', 'high', 'low', 'open_932', 'open_933',
              'volume_931', 'volume_932', 'turnover_proxy']
    raw = pd.concat([pd.read_parquet(cache / f'{year}.parquet', columns=fields)
                     for year in years], ignore_index=True)
    validate_days(raw.day)
    return {name: raw.pivot(index='day', columns='code', values=name)
            for name in fields[2:]}


def discover(data):
    close = data['close']
    high = data['high']
    low = data['low']
    turnover = data['turnover_proxy']
    returns = (close / close.shift() - 1).clip(-0.10, 0.10)
    momentum = np.log1p(returns).rolling(60).sum()
    deviation = np.log1p(returns).rolling(5).sum()
    median_turnover = turnover.rolling(20).median()
    liquid = momentum.notna() & (median_turnover >= 100_000)
    volatility = returns.rolling(20).std()
    day_range = (high - low) / close
    relative_turnover = turnover / median_turnover
    closes_high = (close - low) / (high - low).replace(0, np.nan)
    previous_peak = high.rolling(20).max().shift(1)
    criteria = {
        'trend': momentum.div(volatility.clip(lower=0.01)),
        'one_day_reversal': -returns,
        'five_day_reversal': -deviation,
        'pullback_in_uptrend': (-deviation).where((momentum > 0) & (deviation < 0)),
        'selloff_recovery': closes_high.where((returns < -0.02) & (relative_turnover > 1)),
        'volume_breakout': relative_turnover.where((close > previous_peak) & (relative_turnover > 1)),
        'range_compression': (-day_range.rolling(5).mean()).where(momentum > 0),
    }
    return criteria, liquid


def audited_open(open_price, volume, previous):
    band = (open_price / previous - 1).abs() < 0.048
    return open_price.where(band & (volume >= 50))


def study(data, holding_periods):
    criteria, liquid = discover(data)
    previous = data['close'].shift(1)
    buy = audited_open(data['open_933'], data['volume_932'], previous).shift(-1)
    sell = audited_open(data['open_932'], data['volume_931'], previous)
    output = []
    for holding_period in holding_periods:
        # Both entry and exit use observed minute opens, with a simple
        # round-trip hurdle. Missing exits remain censored and are counted.
        exit_price = sell.shift(-(1 + holding_period))
        price_return = exit_price / buy - 1
        for name, score in criteria.items():
            ranked = score.where(liquid).rank(axis=1, pct=True, method='average')
            top = ranked >= 0.9
            outcome = price_return.where(top)
            selected = top.sum(axis=1)
            matched = outcome.notna().sum(axis=1)
            day_return = outcome.mean(axis=1)
            reference_return = price_return.where(liquid).mean(axis=1)
            final_signal = day_return.index[-2 - holding_period]
            valid = (day_return.index >= 20200101) & (day_return.index <= min(20221220, final_signal))
            event = day_return.loc[valid]
            ref = reference_return.reindex(event.index).where(event.notna())
            output.append({
                'signal': name, 'holding_sessions': holding_period,
                'signal_dates': int(event.count()),
                'selected_events': int(selected.loc[valid].sum()),
                'matched_events': int(matched.loc[valid].sum()),
                'gross_mean': float(event.mean()),
                'net_40bp_mean': float(event.mean() - 0.004),
                'relative_to_liquid_universe': float((event - ref).mean()),
                'years_gross': {str(int(year)): float(values.mean())
                                for year, values in event.groupby(event.index // 10000)},
            })
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--holding-sessions', nargs='+', type=int, default=(1, 5))
    args = parser.parse_args()
    if any(not 1 <= value <= 60 for value in args.holding_sessions):
        parser.error('holding sessions must be from 1 to 60')
    results = study(load_features(args.cache), args.holding_sessions)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2), encoding='utf-8')
    for row in results:
        print(row['signal'], row['holding_sessions'], f"net={row['net_40bp_mean']:+.3%}",
              f"relative={row['relative_to_liquid_universe']:+.3%}", flush=True)


if __name__ == '__main__':
    main()
