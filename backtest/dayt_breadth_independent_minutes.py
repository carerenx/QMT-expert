"""Replay frozen v0638 against the archived September–November 2025 minute sample."""

import argparse
import json
from pathlib import Path

import pandas as pd

from backtest.dayt_breadth_reversal_validation import OUTPUT, run_cohort
from backtest.dayt_transfer_validation import CAPITAL, SOURCE, digest, load_panel, simulate
from backtest.redis_minute_audit import audit_sessions
from Stragety.MiniQMT_Stragety.DayT.DayT_v0638_BreadthReversalDayT import confirmed_window, market_window

ARCHIVE = Path('output/analysis/profit_priority_cross_stock_20')
OUT = OUTPUT / 'independent_minutes_2025'


def raw_price_check(panel):
    stocks, calendar, _, _ = load_panel(SOURCE, 240)
    archive = pd.read_pickle(SOURCE / 'candidate_daily_raw.pkl')
    proxies = panel['proxy']
    prices = pd.DataFrame({code: archive[code].close.reindex(stocks[code][0].index) for code in proxies})
    event, window = market_window(prices)
    median = prices.pct_change(20, fill_method=None).shift().median(axis=1)
    result = {}
    for label, dates in (('early', [day for day in calendar if day < '20260601']),
                         ('late', [day for day in calendar if day >= '20260601'])):
        names = panel[label]
        signals = {code: confirmed_window(archive[code].close.reindex(prices.index), window, median) for code in names}
        targets = {'market': dict.fromkeys(names, window), 'confirmed': signals}
        result[label] = {'events': int(event.loc[dates].sum()), 'window_days': int(window.loc[dates].sum())}
        for cost in (5, 10):
            result[label][str(cost)] = run_cohort(stocks, names, dates, cost, targets, OUT / f'modern_raw_{label}_{cost}bps')
    return result


def read_bar(path):
    return pd.read_csv(path, dtype={'time': str}).set_index('time').sort_index()


def legacy_panel(end):
    calendar_path = SOURCE / 'calendar.json'
    calendar = json.loads(calendar_path.read_text())
    dates = [day for day in calendar if '20250915' <= day <= end]
    audit_path = ARCHIVE / 'adjustment_audit.json'
    recorded = json.loads(audit_path.read_text(encoding='utf-8'))
    universe_path = ARCHIVE / 'universe.json'
    universe = json.loads(universe_path.read_text(encoding='utf-8'))
    names = [row['stock'] for row in recorded]
    if len(names) != 20 or len(set(names)) != 20 or set(names) != {row[0] for row in universe['universe']}:
        raise ValueError('legacy research universe does not reconcile')
    panel = OUTPUT / 'panel.json'
    panel_spec = json.loads(panel.read_text())
    proxies = panel_spec['proxy']
    hashes = {p.as_posix(): digest(p) for p in (audit_path, universe_path, panel, calendar_path)}
    stocks = {'adjusted': {}, 'raw': {}}
    for row in recorded:
        code = row['stock']
        paths = {mode: ARCHIVE / code / code / f'{name}.csv' for mode, name in
                 (('minute', 'minute'), ('adjusted', 'front'), ('raw', 'raw'))}
        hashes.update({path.as_posix(): digest(path) for path in paths.values()})
        tape = read_bar(paths['minute']).loc[dates[0] + '000000':dates[-1] + '235959']
        audit = audit_sessions(tape)
        if audit['valid_dates'] != dates:
            raise ValueError(f'{code}: incomplete minute history')
        raw, adjusted = read_bar(paths['raw']), read_bar(paths['adjusted'])
        close = tape.groupby(tape.index.str[:8]).close.last()
        if not close.sub(raw.close.loc[dates]).abs().le(.011).all():
            raise ValueError(f'{code}: daily reference does not reconcile')
        actions = {date: values for date, values in row['events'].items() if date in dates}
        if any(any(values[1:6]) for values in actions.values()):
            raise ValueError(f'{code}: unsupported share action')
        dividends = {date: values[0] for date, values in actions.items()}
        tape = tape.loc[tape.index.str[8:] != '093000']
        sessions = {day: bars for day, bars in tape.groupby(tape.index.str[:8])}
        for mode, frame in (('adjusted', adjusted), ('raw', raw)):
            own_warmup = frame.loc[frame.index < dates[0], 'close'].tail(30)
            series = pd.concat([own_warmup, frame.close.reindex(dates)])
            if len(own_warmup) != 30 or not series.gt(0).all():
                raise ValueError(f'{code}: missing daily warmup')
            stocks[mode][code] = (series, raw.close.shift(), dividends, sessions)
    return stocks, names, dates, proxies, calendar, hashes


def legacy_targets(stocks, proxies, dates, calendar, name, hashes):
    original = json.loads((SOURCE / 'manifest.json').read_text())['sha256']
    warmup = [day for day in calendar if day < dates[0]][-30:]
    path = SOURCE / name
    hashes[path.as_posix()] = digest(path)
    if hashes[path.as_posix()] != original[path.as_posix()]:
        raise ValueError('proxy prices differ from the frozen archive')
    daily = pd.read_pickle(path)
    prices = pd.DataFrame({code: daily[code].close.reindex(warmup + dates) for code in proxies})
    if not prices.gt(0).sum(axis=1).ge(18).all():
        raise ValueError('legacy proxy history lacks sufficient valid daily prices')
    event, window = market_window(prices)
    median = prices.pct_change(20, fill_method=None).shift().median(axis=1)
    confirmed = {}
    for code, data in stocks.items():
        series = data[0]
        confirmed[code] = confirmed_window(series, window.reindex(series.index, fill_value=False), median.reindex(series.index))
    return event, window, {'market': dict.fromkeys(stocks, window), 'confirmed': confirmed}


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    stocks, names, dates, proxies, calendar, hashes = legacy_panel('20251124')
    result = {'dates': [dates[0], dates[-1]], 'sessions': len(dates), 'symbols': len(names)}
    for mode, name in (('adjusted', 'daily_front.pkl'), ('raw', 'candidate_daily_raw.pkl')):
        event, window, targets = legacy_targets(stocks[mode], proxies, dates, calendar, name, hashes)
        outcome = {str(cost): run_cohort(stocks[mode], names, dates, cost, targets, OUT / f'{mode}_{cost}bps')
                   for cost in (5, 10)}
        outcome['events'] = event.loc[dates][event.loc[dates]].index.tolist()
        outcome['window_days'] = int(window.loc[dates].sum())
        result[mode] = outcome
    (OUT / 'manifest.json').write_text(json.dumps(dict(stocks=names, proxies=proxies, calendar=dates, hashes=hashes), indent=2))
    (OUT / 'result.json').write_text(json.dumps(result, indent=2))
    modern = raw_price_check(json.loads((OUTPUT / 'panel.json').read_text()))
    (OUT / 'modern_raw_price_check.json').write_text(json.dumps(modern, indent=2))
    print(json.dumps(result))


def run_same_stocks():
    out = OUTPUT / 'legacy_same_stocks'
    out.mkdir(parents=True, exist_ok=True)
    versions, names, calendar, proxies, market_calendar, hashes = legacy_panel('20260911')
    stocks = versions['raw']
    event, window, targets = legacy_targets(stocks, proxies, calendar, market_calendar, 'candidate_daily_raw.pkl', hashes)
    summary = {}
    for name, first, last in (('independent', '20250915', '20251124'), ('early', '20251125', '20260529'),
                              ('late', '20260601', '20260911')):
        dates = [day for day in calendar if first <= day <= last]
        summary[name] = dict(first=dates[0], last=dates[-1], sessions=len(dates), events=int(event.loc[dates].sum()))
        for cost in (5, 10):
            summary[name][str(cost)] = run_cohort(stocks, names, dates, cost, targets, out / f'{name}_{cost}bps')
    marks, continuous = {}, []
    for code in names:
        profit, _, marks[code], _ = simulate(stocks[code], calendar, 'market', 5, window)
        hold = simulate(stocks[code], calendar, 'hold', 5)[0]
        continuous.append((profit, hold))
    curve = pd.DataFrame(marks).mean(axis=1)
    live = window.reindex(calendar)
    starts = live.index[live & ~live.shift(fill_value=False)].tolist()
    episodes = []
    for i, start in enumerate(starts):
        before = calendar.index(start) - 1
        end = calendar.index(starts[i + 1]) - 1 if i + 1 < len(starts) else len(calendar) - 1
        equity_before = CAPITAL if before < 0 else curve.iloc[before]
        edge = (curve.iloc[end] - equity_before) / CAPITAL
        episodes.append(dict(signal_start=start, accounting_end=calendar[end], return_on_initial=float(edge)))
    pd.DataFrame(episodes).to_csv(out / 'episodes.csv', index=False)
    (out / 'manifest.json').write_text(json.dumps(dict(stocks=names, proxies=proxies, calendar=calendar, hashes=hashes), indent=2))
    result = dict(periods=summary, continuous_return=float(curve.iloc[-1] / CAPITAL - 1),
                  continuous_hold=float(pd.DataFrame(continuous)[1].mean()),
                  positive_episodes=sum(x['return_on_initial'] > 0 for x in episodes), episodes=len(episodes))
    (out / 'result.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result))


def run_matched_dates():
    out = OUTPUT / 'matched_dates'
    out.mkdir(parents=True, exist_ok=True)
    stocks, calendar, _, _ = load_panel(SOURCE, 240)
    spec = json.loads((OUTPUT / 'panel.json').read_text())
    archive = pd.read_pickle(SOURCE / 'candidate_daily_raw.pkl')
    proxies, names = spec['proxy'], spec['late']
    prices = pd.DataFrame({code: archive[code].close.reindex(stocks[code][0].index) for code in proxies})
    event, window = market_window(prices)
    fixed = {'market': dict.fromkeys(names, window)}
    result = {}
    for label, start, end in (('common', '20260601', '20260911'), ('extension', '20260914', '20261124')):
        dates = [day for day in calendar if start <= day <= end]
        panel = {code: archive[code].close.loc[:start].iloc[:-1].tail(61).pct_change().std() for code in names}
        ranked = sorted(names, key=lambda code: (panel[code], code))
        result[label] = dict(days=len(dates), events=int(event.loc[dates].sum()))
        for cost in (5, 10):
            groups = {'all': names, 'low_vol': ranked[:20], 'high_vol': ranked[20:]}
            result[label][str(cost)] = {group: run_cohort(stocks, subset, dates, cost, fixed,
                out / f'{label}_{group}_{cost}bps')['market'] for group, subset in groups.items()}
        result[label]['prior_daily_volatility'] = panel
    (out / 'result.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    checks = parser.add_mutually_exclusive_group()
    checks.add_argument('--same-stocks', action='store_true')
    checks.add_argument('--matched-dates', action='store_true')
    args = parser.parse_args()
    if args.same_stocks:
        run_same_stocks()
    elif args.matched_dates:
        run_matched_dates()
    else:
        run()
