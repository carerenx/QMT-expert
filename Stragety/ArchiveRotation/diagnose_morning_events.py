"""Test prior-session shocks and a next-morning confirmation using minute quotes."""

import argparse
import json
from pathlib import Path

import numpy as np

from Stragety.ArchiveRotation.date_scope import MIN_YEAR
from Stragety.ArchiveRotation.diagnose_candidates import audited_open, load_features


def study(data, validate):
    close = data['close']
    returns = close.pct_change(fill_method=None)
    previous = close.shift()
    turnover = data['turnover_proxy']
    median_turnover = turnover.rolling(20).median().shift()
    opening = data['open_932'] / previous - 1
    prior_return = returns.shift()
    breadth = (returns > 0).where(returns.notna()).mean(axis=1).shift()
    near_high = ((close - data['low']) / (data['high'] - data['low']).replace(0, np.nan)).shift()
    eligible = (median_turnover >= 100_000) & prior_return.notna()
    panic = (eligible & (prior_return < -0.035) & (opening >= 0.01)).where(
        breadth < 0.15, False, axis=0)
    conditions = {'panic_breadth_then_gap_up': panic}
    if not validate:
        conditions.update({
            'after_limit_moderate_gap': eligible & (prior_return >= 0.095) & (opening >= 0) & (opening <= 0.035),
            'after_limit_negative_gap': eligible & (prior_return >= 0.095) & (opening < 0),
            'limit_down_recovery': eligible & (prior_return <= -0.095) & (opening >= 0),
            'heavy_selloff_close_high': (eligible & (prior_return < -0.03) & (near_high > 0.55)
                                         & (turnover.shift() >= median_turnover * 1.5) & (opening >= 0.005)),
            'strong_candle_gap_up': (eligible & (prior_return >= 0.06) & (opening > 0.01)
                                     & (opening < 0.04) & (near_high > 0.8)),
        })
    buy = audited_open(data['open_933'], data['volume_932'], previous)
    sell = audited_open(data['open_932'], data['volume_931'], previous)
    start, end = (20230101, 20231220) if validate else (20200101, 20221220)
    output = []
    for holding in ((5,) if validate else (1, 3, 5)):
        pair = (sell.shift(-holding) / buy - 1).loc[start:end]
        for name, condition in conditions.items():
            observed = pair.where(condition)
            daily = observed.mean(axis=1).dropna()
            net = daily - 0.004
            output.append({
                'signal': name, 'holding_sessions': holding, 'signal_dates': len(net),
                'selected_events': int(condition.loc[start:end].sum().sum()),
                'matched_events': int(observed.notna().sum().sum()),
                'net_40bp_mean': float(net.mean()) if len(net) else None,
                'relative_to_same_day_pool': float((daily - pair.where(eligible).mean(axis=1)).mean())
                if len(net) else None,
                'years_net': {str(int(year)): float(rows.mean())
                              for year, rows in net.groupby(net.index // 10000)},
            })
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--validation', action='store_true')
    args = parser.parse_args()
    years = (2022, 2023) if args.validation else range(MIN_YEAR, 2023)
    results = study(load_features(args.cache, years), args.validation)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2), encoding='utf-8')
    for row in results:
        print(row['signal'], row['holding_sessions'], row['signal_dates'],
              row['net_40bp_mean'], flush=True)


if __name__ == '__main__':
    main()
