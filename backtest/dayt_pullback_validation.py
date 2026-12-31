"""Validate a fixed pullback policy and attribute v0636's exposure effect."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from backtest.dayt_transfer_validation import CAPITAL, SOURCE, load_panel, simulate
from Stragety.MiniQMT_Stragety.DayT.DayT_v0637_PullbackReentryDayT import pullback_exposure

OUTPUT = Path('output/analysis/dayt_v0637_pullback')
PRIOR = Path('output/analysis/dayt_v0636_transfer')


def exposures(sessions, equity, fills):
    shares = {trade[0][:8]: trade[-1] for trade in fills}
    position = pd.Series(shares, dtype=float).reindex(equity.index).ffill().fillna(0)
    price = pd.Series({day: sessions[day].close.iloc[-1] for day in equity.index})
    return float((position * price / equity).mean())


def difference(symbol, data, equity, benchmark, actions, benchmark_actions):
    exposure = exposures(data[-1], equity, actions)
    control_exposure = exposures(data[-1], benchmark, benchmark_actions)
    weight = min(1., exposure / control_exposure) if control_exposure else 0.
    matched = CAPITAL + weight * (benchmark - CAPITAL)
    row = {'symbol': symbol, 'net_return': equity.iloc[-1] / CAPITAL - 1,
           'hold_return': benchmark.iloc[-1] / CAPITAL - 1, 'excess_matched': (equity.iloc[-1] - matched.iloc[-1]) / CAPITAL,
           'exposure': exposure, 'hold_exposure': control_exposure, 'fills': len(actions)}
    return row, matched


def cohort(stocks, names, dates, bps, multiplier, folder):
    rows, paths, controls, records = [], {}, {}, []
    for code in names:
        data = stocks[code]
        target = pullback_exposure(data[0], multiplier)
        _, dd, marks, fills = simulate(data, dates, 'pullback', bps, target)
        _, hold_dd, benchmark, hold_fills = simulate(data, dates, 'hold', bps)
        equity, hold = pd.Series(marks), pd.Series(benchmark)
        row, matched = difference(code, data, equity, hold, fills, hold_fills)
        rows.append(dict(row, drawdown=dd, hold_drawdown=hold_dd))
        paths[code], controls[code] = equity, matched
        records.extend((code, rule, *trade) for rule, trades in (('pullback', fills), ('hold', hold_fills)) for trade in trades)
    result = pd.DataFrame(rows)
    folder.mkdir(parents=True, exist_ok=True)
    result.to_csv(folder / 'stocks.csv', index=False)
    pd.DataFrame(records, columns=['symbol', 'rule', 'signal_bar', 'fill_bar', 'shares', 'price', 'fee', 'cash', 'position']).to_csv(folder / 'fills.csv', index=False)
    path = pd.DataFrame(paths).mean(axis=1)
    control = pd.DataFrame(controls).mean(axis=1)
    path.rename('strategy').to_frame().join(control.rename('matched_hold')).to_csv(folder / 'equity.csv')
    session_blocks = path.iloc[39::40].to_numpy()
    segment_returns = session_blocks / np.r_[CAPITAL, session_blocks[:-1]] - 1
    delta = (path - control) / CAPITAL
    delta.index = pd.to_datetime(delta.index, format='%Y%m%d')
    weekly = delta.resample('W-FRI').last()
    increments = weekly.diff().fillna(weekly.iloc[0]).to_numpy()
    rng = np.random.default_rng(637)
    starts = rng.integers(0, len(increments) - 2, (5000, (len(increments) + 2) // 3))
    draws = increments[(starts[:, :, None] + np.arange(3)).reshape(5000, -1)[:, :len(increments)]]
    traded = int(result.fills.gt(0).sum())
    stronger = int(result.excess_matched.gt(0).sum())
    passed = (result.net_return.mean() > 0 and result.excess_matched.mean() > 0 and stronger > len(names) / 2
              and traded >= len(names) / 2 and int((segment_returns > 0).sum()) >= 2)
    return dict(mean_return=float(result.net_return.mean()), hold_return=float(result.hold_return.mean()),
                matched_excess=float(result.excess_matched.mean()), exposure=float(result.exposure.mean()),
                median_drawdown=float(result.drawdown.median()), fills=int(result.fills.sum()),
                traded=traded, stronger=stronger, segments=segment_returns.tolist(),
                weekly_block_95pct=np.quantile(draws.sum(axis=1), [.025, .975]).tolist(), passed=bool(passed))


def prior_exposure(stocks):
    results = {}
    for prior in (PRIOR, PRIOR / 'breadth'):
        names = json.loads((prior / 'panel.json').read_text())['validation']
        curve = pd.read_csv(prior / 'equity_5bps.csv', header=[0, 1], index_col=0)
        curve.index = curve.index.astype(str)
        fills = pd.read_csv(prior / 'fills_5bps.csv', dtype={'signal_bar': str, 'fill_bar': str})
        rule = next(n for n in curve.columns.get_level_values(1) if n != 'hold')
        rows = []
        for symbol in names:
            trades = fills.loc[fills.symbol == symbol]
            sides = [list(trades.loc[trades.rule == name, ['signal_bar', 'position']].itertuples(index=False, name=None))
                     for name in (rule, 'hold')]
            row, matched = difference(symbol, stocks[symbol], curve[(symbol, rule)], curve[(symbol, 'hold')], *sides)
            rows.append(dict(row, matched_return=matched.iloc[-1] / CAPITAL - 1))
        results[rule] = pd.DataFrame(rows).mean(numeric_only=True).to_dict()
    return results


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    stocks, dates, rejected, hashes = load_panel(SOURCE, 180)
    names = list(stocks)
    development, validation = names[100:120], names[120:180]
    # MA60 slope over 20 sessions needs a longer warmup than v0636's MA50.
    calendar = json.loads((SOURCE / 'calendar.json').read_text())
    warmup = [day for day in calendar if day < dates[0]][-80:]
    daily = pd.read_pickle(SOURCE / 'daily_front.pkl')
    for code in development + validation:
        prices = daily[code].reindex(warmup + dates).close
        if len(warmup) != 80 or not prices.gt(0).all():
            raise ValueError(f'{code} lacks MA60-slope warmup')
        stocks[code] = (prices, *stocks[code][1:])
    early = [d for d in dates if d < '20260601']
    late = [d for d in dates if d >= '20260601']
    (OUTPUT / 'panel.json').write_text(json.dumps(dict(development=development, validation=validation,
        calendar=dates, rejected=rejected, hashes=hashes), indent=2))
    prior = prior_exposure(stocks)
    train = {m: cohort(stocks, development, early, 5, m, OUTPUT / f'dev_{m}') for m in (1., 1.5)}
    chosen = max(train, key=lambda m: train[m]['matched_excess'])
    test = {cost: cohort(stocks, validation, late, cost, chosen, OUTPUT / f'test_{cost}') for cost in (5, 10)}
    result = dict(prior_exposure=prior, development=train, chosen=chosen, validation=test)
    (OUTPUT / 'result.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result))


if __name__ == '__main__':
    main()
