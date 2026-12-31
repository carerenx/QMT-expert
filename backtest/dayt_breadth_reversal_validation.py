"""Run the fixed v0638 rules on two previously unused QMT stock cohorts."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from backtest.dayt_pullback_validation import difference
from backtest.dayt_transfer_validation import SOURCE, load_panel, simulate
from Stragety.MiniQMT_Stragety.DayT.DayT_v0638_BreadthReversalDayT import confirmed_window, market_window

OUTPUT = Path('output/analysis/dayt_v0638_breadth_reversal')


def daily_returns(frame, target, dates, bps):
    cash, shares = 1., 0.
    for day, bar in frame.loc[dates].iterrows():
        if target.loc[day] and not shares:
            shares = cash / (bar.open * (1 + bps / 10000) * 1.00026)
            cash = 0.
        elif not target.loc[day] and shares:
            cash = shares * bar.open * (1 - bps / 10000) * .99924
            shares = 0.
    return cash + shares * frame.loc[dates[-1], 'close'] - 1


def prior_daily(proxies, research_names):
    series = pd.read_pickle(SOURCE / 'daily_front.pkl')
    market = json.loads((SOURCE / 'calendar.json').read_text())
    dates = [day for day in market if '20250102' <= day < '20251125']
    warmup = [day for day in market if day < dates[0]][-30:]
    prices = pd.DataFrame({code: series[code].close.reindex(warmup + dates) for code in proxies})
    if len(warmup) != 30 or not prices.gt(0).sum(axis=1).ge(18).all():
        raise ValueError('incomplete reference history for the earlier-window daily diagnostic')
    event, window = market_window(prices)
    benchmark = prices.pct_change(20, fill_method=None).shift().median(axis=1)
    hold = pd.Series(True, index=dates)
    rows = []
    for code in research_names:
        frame = series[code].reindex(warmup + dates)
        if not frame[['open', 'close']].gt(0).all().all():
            continue
        confirmed = confirmed_window(frame.close, window, benchmark)
        for bps in (5, 10):
            rows.append((code, bps, daily_returns(frame, hold, dates, bps),
                         daily_returns(frame, window, dates, bps), daily_returns(frame, confirmed, dates, bps)))
    results = pd.DataFrame(rows, columns=['symbol', 'bps', 'hold', 'market', 'confirmed'])
    results.to_csv(OUTPUT / 'prior_daily_diagnostic.csv', index=False)
    return dict(first=dates[0], last=dates[-1], sessions=len(dates), stocks=int(results.symbol.nunique()),
                events=int(event.loc[dates].sum()), results=results.groupby('bps')[['hold', 'market', 'confirmed']].mean().to_dict('index'))


def run_cohort(stocks, names, dates, bps, targets, folder):
    rows, fills = [], []
    for code in names:
        data = stocks[code]
        _, hold_dd, hold_marks, hold_fills = simulate(data, dates, 'hold', bps)
        fills.extend((code, 'hold', *trade) for trade in hold_fills)
        for rule, signals in targets.items():
            _, dd, marks, trades = simulate(data, dates, rule, bps, signals[code])
            row, _ = difference(code, data, pd.Series(marks), pd.Series(hold_marks), trades, hold_fills)
            rows.append(dict(row, rule=rule, drawdown=dd, hold_drawdown=hold_dd,
                             matched_return=row['net_return'] - row['excess_matched']))
            fills.extend((code, rule, *trade) for trade in trades)
    table = pd.DataFrame(rows)
    folder.mkdir(parents=True, exist_ok=True)
    table.to_csv(folder / 'stocks.csv', index=False)
    pd.DataFrame(fills, columns=['symbol', 'rule', 'signal_bar', 'fill_bar', 'shares', 'price', 'fee', 'cash', 'position']).to_csv(folder / 'fills.csv', index=False)
    summaries = {}
    for rule, group in table.groupby('rule'):
        average = group[['net_return', 'hold_return', 'matched_return', 'excess_matched', 'exposure']].mean().to_dict()
        traded = int(group.fills.gt(0).sum())
        summaries[rule] = dict(average, traded=traded, outperform=int(group.excess_matched.gt(0).sum()),
                               median_drawdown=float(group.drawdown.median()), fills=int(group.fills.sum()),
                               passes=(average['net_return'] > 0 and average['excess_matched'] > 0
                                       and traded >= len(names) / 2))
    return summaries


def timing_placebo(stocks, names, dates, targets):
    controls = {code: simulate(stocks[code], dates, 'hold', 5)[2:] for code in names}
    results = {}
    for offset in range(10, len(dates) - 9, 10):
        excess = []
        for code in names:
            target = pd.Series(np.roll(targets[code].loc[dates].to_numpy(), offset), index=dates)
            _, _, marks, trades = simulate(stocks[code], dates, 'placebo', 5, target)
            hold, hold_trades = controls[code]
            row, _ = difference(code, stocks[code], pd.Series(marks), pd.Series(hold), trades, hold_trades)
            excess.append(row['excess_matched'])
        results[offset] = float(np.mean(excess))
    return results


def main():
    stocks, calendar, rejected, hashes = load_panel(SOURCE, 240)
    names = list(stocks)
    proxies = names[:20]
    early_names, late_names = names[180:200], names[200:240]
    prices = pd.DataFrame({code: stocks[code][0] for code in proxies})
    event, window = market_window(prices)
    median = prices.pct_change(20).shift().median(axis=1)
    test_names = early_names + late_names
    targets = {'market': dict.fromkeys(test_names, window),
               'confirmed': {code: confirmed_window(stocks[code][0], window, median) for code in test_names}}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    metadata = dict(proxy=proxies, early=early_names, late=late_names, calendar=calendar, rejected=rejected, hashes=hashes)
    (OUTPUT / 'panel.json').write_text(json.dumps(metadata, indent=2))
    event.loc[calendar].rename('event').to_frame().join(window.rename('window')).to_csv(OUTPUT / 'market.csv')
    results = {}
    early = [date for date in calendar if date < '20260601']
    late = [date for date in calendar if date >= '20260601']
    for name, panel, dates in (('early', early_names, early), ('late', late_names, late)):
        results[name] = {'events': int(event.loc[dates].sum()), 'window_days': int(window.loc[dates].sum()),
                         'period': [dates[0], dates[-1]], 'stocks': len(panel)}
        for bps in (5, 10):
            results[name][str(bps)] = run_cohort(stocks, panel, dates, bps, targets, OUTPUT / f'{name}_{bps}bps')
        results[name]['timing_placebo_5bps'] = timing_placebo(stocks, panel, dates, targets['confirmed'])
    results['prior_daily_diagnostic'] = prior_daily(proxies, test_names)
    (OUTPUT / 'result.json').write_text(json.dumps(results, indent=2))
    print(json.dumps(results))


if __name__ == '__main__':
    main()
