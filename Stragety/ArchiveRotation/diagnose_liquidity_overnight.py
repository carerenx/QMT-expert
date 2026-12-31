"""Costed event screen, not an account backtest or an executable strategy.

    python -m Stragety.ArchiveRotation.diagnose_liquidity_overnight --cache output/analysis/archive_rotation/late_signal_cache_2020 --daily-reference output/analysis/archive_rotation/daily_reference --output output/analysis/archive_rotation/liquidity_overnight_train.json

Use only 2020+ data. Inspect bottom-30% turnover stocks, optionally after a
2% intraday decline/rise, buying at 14:55 and exiting next session at 09:32.
Add --window morning_to_afternoon to buy at 09:33 and exit next day 14:55;
that mode screens prices/moves at 09:32, before the entry, without late data.
Prior 60-session history, CNY 3 price and CNY 5m median-turnover floors,
point-in-time ST flag, 10bp each-way slippage, fees/minimum commission and
2% observed-volume sizing apply. Actual 14:55 volume is unavailable in this
cache. Report complete-exit averages separately from partial-sale cash plus
remaining inventory marked at next-day close (last mark if suspended). These
event averages cannot establish a continuous account return or liquidation.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR
from Stragety.ArchiveRotation.execution import load_panel
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


def signal_masks(data, window):
    observed = data['open_932'] if window == 'morning_to_afternoon' else data['close_1454']
    turnover = data['turnover_proxy'].shift().rolling(20).median()
    eligible = (data['close'].shift().rolling(60).count().ge(60) & turnover.ge(50_000)
                & observed.ge(3) & data['risk_warning'].eq(0))
    low = eligible & turnover.where(eligible).rank(axis=1, pct=True).le(.30)
    move = observed / data['execution_preclose'] - 1
    return {'eligible_control': eligible, 'low_turnover': low,
            'low_turnover_decline': low & move.lt(-.02),
            'low_turnover_rise': low & move.gt(.02)}


def study(cache, reference_dir, validation=False, signal=None, window='overnight'):
    years = range(MIN_YEAR, 2024 if validation else 2023)
    fields = ['day', 'code', 'close', 'turnover_proxy', 'close_1454', 'open_1455',
              'volume_1454', 'open_932', 'volume_931', 'volume_932', 'open_933', 'volume_933']
    panel = load_panel(cache, years, fields=fields)
    panel = panel.merge(read_reference(reference_dir, years), on=['day', 'code'],
                        how='left', validate='one_to_one')
    data = {key: panel.pivot(index='day', columns='code', values=key)
            for key in fields[2:] + ['risk_warning', 'execution_preclose']}
    conditions = signal_masks(data, window)
    morning = window == 'morning_to_afternoon'
    entry_price = data['open_933'] if morning else data['open_1455']
    entry_volume = (np.minimum(data['volume_932'], data['volume_933']) if morning
                    else data['volume_1454'])
    entry = (entry_price * 1.001).round(2)
    entry = entry.where((entry / data['execution_preclose'] - 1).abs().lt(.098))
    quantity = np.minimum(np.floor(8_333 / entry / 100) * 100,
                          np.floor(entry_volume * .02) * 100)
    buy_value = entry * quantity
    buy_fee = (buy_value * .00025).clip(lower=5).add(
        buy_value.mul(pd.Series(np.where(entry.index >= 20220429, .00001, .00002),
                                 index=entry.index), axis=0))
    sale = ((data['open_1455'] if morning else data['open_932']) * .999).round(2)
    band = pd.DataFrame(np.where(data['risk_warning'].eq(1), .048, .098),
                        index=sale.index, columns=sale.columns)
    sale = sale.where((sale / data['execution_preclose'] - 1).abs().lt(band)).shift(-1)
    exit_volume = (data['volume_1454'] if morning else
                   np.minimum(data['volume_931'], data['volume_932']))
    capacity = (exit_volume * 2).shift(-1)
    sale_value = sale * quantity
    next_day = pd.Series(entry.index, index=entry.index).shift(-1)
    rate = pd.Series(np.where(next_day >= 20230828, .0005, .001)
                     + np.where(next_day >= 20220429, .00001, .00002), index=entry.index)
    sale_fee = (sale_value * .00025).clip(lower=5) + sale_value.mul(rate, axis=0)
    outcome = ((sale_value - sale_fee) / (buy_value + buy_fee) - 1).where(capacity.ge(quantity))
    # Do not silently delete a position merely because its target exit failed.
    # Partial sale proceeds plus marked remaining shares are an event equity
    # diagnostic, not liquidated cash or a multi-day account simulation.
    sold = np.minimum(quantity, np.floor(capacity / 100) * 100).where(sale.notna(), 0)
    partial_value = (sale * sold).fillna(0)
    partial_fee = ((partial_value * .00025).clip(lower=5)
                   + partial_value.mul(rate, axis=0)).where(sold.gt(0), 0)
    remaining = quantity - sold
    marked = data['close'].ffill().shift(-1)
    equity_return = ((partial_value - partial_fee + remaining * marked)
                     / (buy_value + buy_fee) - 1)
    # Purge the last observation: no exit inside this evaluation interval.
    dates = entry.index[(entry.index // 10000 == 2023) if validation else
                        (entry.index // 10000 <= 2022)][:-1]
    results = []
    for name, condition in conditions.items():
        if signal is not None and name != signal:
            continue
        selected = condition.loc[dates]
        entered = selected & quantity.loc[dates].ge(100) & entry.loc[dates].notna()
        trades = outcome.loc[dates].where(entered)
        daily = trades.mean(axis=1).dropna()
        gross = (sale / entry - 1).loc[dates].where(trades.notna()).mean(axis=1).dropna()
        substantial = trades.where(buy_value.loc[dates].ge(5_000))
        substantial_daily = substantial.mean(axis=1).dropna()
        carried = equity_return.loc[dates].where(entered)
        large_carried = carried.where(buy_value.loc[dates].ge(5_000))
        large_carried_daily = large_carried.mean(axis=1).dropna()
        results.append(dict(signal=name, window=window, selected=int(selected.sum().sum()),
                            indicative_entries=int(entered.sum().sum()),
                            matched_exits=int(trades.count().sum()),
                            censored_exits=int((entered & trades.isna()).sum().sum()),
                            dates=len(daily), mean_net=float(daily.mean()),
                            mean_price_return_after_slippage=float(gross.mean()),
                            mean_fee_drag=float((gross - daily).mean()),
                            matched_median_notional=float(buy_value.loc[dates].where(trades.notna()).stack().median()),
                            notional_5000_matches=int(substantial.count().sum()),
                            notional_5000_dates=len(substantial_daily),
                            notional_5000_mean_net=float(substantial_daily.mean()),
                            next_day_marked_mean_net=float(carried.mean(axis=1).mean()),
                            notional_5000_marked_mean_net=float(large_carried.mean(axis=1).mean()),
                            marked_events=int(carried.count().sum()),
                            notional_5000_marked_yearly={str(year): float(values.mean()) for year, values
                                in large_carried_daily.groupby(large_carried_daily.index // 10000)},
                            yearly={str(year): float(values.mean()) for year, values
                                    in daily.groupby(daily.index // 10000)}))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--validation', action='store_true')
    parser.add_argument('--window', choices=('overnight', 'morning_to_afternoon'), default='overnight')
    parser.add_argument('--signal', choices=('low_turnover', 'low_turnover_decline', 'low_turnover_rise'))
    args = parser.parse_args()
    if args.validation and args.signal is None:
        parser.error('validation requires one frozen signal')
    results = study(args.cache, args.daily_reference, args.validation, args.signal, args.window)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2), encoding='utf-8')
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
