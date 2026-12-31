"""Measure net returns after an observed opening limit-price release."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR
from Stragety.ArchiveRotation.execution import load_panel
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


OBSERVATION = tuple(range(931, 939))
EVENTS = ('lower_locked', 'lower_touched', 'upper_locked', 'upper_touched')
HORIZONS = (1, 3, 5)


def limits_for(panel):
    st = panel.risk_warning.eq(1)
    star = panel.code.str.startswith('sh688')
    chinext = panel.code.str.startswith(('sz300', 'sz301')) & panel.day.ge(20200824)
    # No ST entry. The conservative 5% band also applies to an existing
    # position that becomes ST before its scheduled exit.
    band = np.select([st, star | chinext], [.05, .20], default=.10)
    reference = panel.execution_preclose
    upper = np.floor(reference * (1 + band) * 100 + .500000001) / 100
    lower = np.floor(reference * (1 - band) * 100 + .500000001) / 100
    return lower, upper


def observations(panel):
    panel = panel.sort_values(['code', 'day']).copy()
    liquid = panel.groupby('code', sort=False).turnover_proxy.transform(
        lambda series: series.shift().rolling(20).median()).ge(100_000)
    settled = panel.groupby('code', sort=False).cumcount().ge(60)
    available = panel.trading.eq(1) & panel.execution_preclose.ge(5)
    eligible = available & liquid & settled & panel.risk_warning.eq(0)
    lower, upper = limits_for(panel)
    high = panel[[f'high_{minute}' for minute in OBSERVATION]].to_numpy()
    low = panel[[f'low_{minute}' for minute in OBSERVATION]].to_numpy()
    lower_array = lower.to_numpy()[:, None]
    upper_array = upper.to_numpy()[:, None]
    # Include zero-volume locked bars as evidence of the previous state,
    # but require a genuinely traded 09:38 bar completely off both rails.
    low_locked = (np.abs(high - lower_array) < .005).any(axis=1)
    high_locked = (np.abs(low - upper_array) < .005).any(axis=1)
    low_touched = (np.abs(low - lower_array) < .005).any(axis=1)
    high_touched = (np.abs(high - upper_array) < .005).any(axis=1)
    resumed = (panel.volume_938.ge(50) & panel.low_938.gt(lower)
               & panel.high_938.lt(upper))
    events = {
        'lower_locked': eligible & resumed & low_locked,
        'lower_touched': eligible & resumed & low_touched & ~low_locked,
        'upper_locked': eligible & resumed & high_locked,
        'upper_touched': eligible & resumed & high_touched & ~high_locked,
    }
    entry_quote = (panel.open_939.where(eligible & panel.volume_938.ge(50)
                                      & panel.open_939.gt(lower) & panel.open_939.lt(upper)))
    sell_quote = (panel.open_932.where(available & panel.volume_931.ge(50)
                                     & panel.open_932.gt(lower) & panel.open_932.lt(upper)
                                     & panel.high_931.gt(lower)))
    return events, entry_quote, sell_quote


def measure(panel, start, end, board, chosen=None):
    panel = panel.sort_values(['code', 'day']).reset_index(drop=True)
    events, entry, sell = observations(panel)
    days = pd.Index(sorted(panel.day.unique()))
    buy_day = days.get_indexer(panel.day)
    exit_matrix = panel.assign(exit_price=sell).pivot(index='day', columns='code', values='exit_price')
    exit_matrix = exit_matrix.reindex(days)
    sell_codes = exit_matrix.columns.get_indexer(panel.code)
    result = []
    for horizon in HORIZONS:
        if chosen is not None and horizon != chosen[1]:
            continue
        chosen_date = buy_day + horizon
        planned = (chosen_date < len(days)) & (panel.day >= start) & (panel.day <= end)
        # Allow up to two sessions to get an executable quote. All exits
        # must still be inside this stage, including deferred fills.
        target = np.full(len(panel), np.nan)
        for delay in range(3):
            indices = np.flatnonzero(planned & (chosen_date + delay < len(days)) & np.isnan(target))
            terminal = chosen_date[indices] + delay
            eligible = days.to_numpy()[terminal] <= end
            indices = indices[eligible]
            target[indices] = exit_matrix.to_numpy()[chosen_date[indices] + delay, sell_codes[indices]]
        for name, event in events.items():
            if chosen is not None and name != chosen[0]:
                continue
            signal = planned & event
            bought = signal & entry.notna()
            matched = bought & np.isfinite(target)
            realized = (target[matched] / entry[matched] - 1).rename('gross')
            daily = realized.groupby(panel.day[matched]).mean()
            context = target / entry - 1
            benchmark = context.loc[planned].groupby(panel.day[planned]).median()
            result.append(dict(board=board, event=name, sessions=horizon,
                               signals=int(signal.sum()), entries=int(bought.sum()),
                               exits=int(matched.sum()), signal_dates=len(daily),
                               net_40bp=float(daily.mean() - .004) if len(daily) else None,
                               relative=float((daily - benchmark).mean()) if len(daily) else None,
                               yearly_net_40bp={str(int(year)): float(returns.mean() - .004)
                                                for year, returns in daily.groupby(daily.index // 10000)}))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--board', choices=('main', 'growth'), required=True)
    parser.add_argument('--stage', choices=('train', 'validation'), default='train')
    parser.add_argument('--event', choices=EVENTS)
    parser.add_argument('--sessions', type=int, choices=HORIZONS)
    args = parser.parse_args()
    if args.stage == 'validation' and (args.event is None or args.sessions is None):
        parser.error('validation requires a frozen event and holding period')
    years = range(MIN_YEAR, 2023) if args.stage == 'train' else (2022, 2023)
    order_fields = [f'{field}_{minute}' for minute in OBSERVATION for field in ('high', 'low')]
    fields = ['day', 'code', 'turnover_proxy', 'volume_931', 'volume_938',
              'open_932', 'open_939', *order_fields]
    panel = load_panel(args.cache, years, args.supplement, fields)
    refs = read_reference(args.daily_reference, years)
    panel = panel.merge(refs[['day', 'code', 'execution_preclose', 'risk_warning', 'trading']],
                        on=['day', 'code'], how='left', validate='one_to_one')
    start, end = (20200101, 20221231) if args.stage == 'train' else (20230101, 20231231)
    chosen = (args.event, args.sessions) if args.event is not None else None
    results = measure(panel, start, end, args.board, chosen)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2), encoding='utf-8')
    for row in results:
        print(row['event'], row['sessions'], row['signal_dates'], row['entries'], row['exits'],
              row['net_40bp'], row['relative'], flush=True)


if __name__ == '__main__':
    main()
