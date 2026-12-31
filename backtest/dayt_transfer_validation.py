"""Reproduce the frozen multi-stock and time-held-out DayT study."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.MiniQMT_Stragety.DayT.DayT_v0636_TransferableTrendDayT import CANDIDATES, filtered_exposure, target_exposure
from Stragety.MiniQMT_Stragety.core.dayt_net_risk import FeeEstimate

SOURCE = Path('analysis/dayt_v0628_qmt_1m_20261125')
OUTPUT = Path('output/analysis/dayt_v0636_transfer')
CAPITAL = 17127.58
FEE = FeeEstimate()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_panel(source, quantity=60):
    manifest = json.loads((source / 'manifest.json').read_text(encoding='utf-8'))
    hashes = {Path(name).name: value for name, value in manifest['sha256'].items()}
    for name in ('calendar.json', 'daily_front.pkl', 'candidate_daily_raw.pkl', 'candidate_factors.pkl'):
        if digest(source / name) != hashes[name]:
            raise ValueError(f'archive hash mismatch: {name}')
    dates = json.loads((source / 'calendar.json').read_text())
    window = [d for d in dates if '20251125' <= d <= '20261124']
    warmup = [d for d in dates if d < window[0]][-60:]
    raw = pd.read_pickle(source / 'candidate_daily_raw.pkl')
    daily = pd.read_pickle(source / 'daily_front.pkl')
    factors = pd.read_pickle(source / 'candidate_factors.pkl')
    eligible = set(raw) & set(daily) & set(factors)
    eligible -= {'601869.SH', '600584.SH'}
    ranked = sorted(eligible, key=lambda s: hashlib.sha256(('dayt-transfer-0636:' + s).encode()).hexdigest())
    stocks = {}
    rejected = {}
    clocks = [*pd.date_range('09:31', '11:30', freq='min').strftime('%H%M%S'),
              *pd.date_range('13:01', '15:00', freq='min').strftime('%H%M%S')]
    required = [day + t for day in window for t in clocks]
    for symbol in ranked:
        name = symbol + '_1m_full.csv'
        if name not in hashes:
            continue
        if digest(source / name) != hashes[name]:
            raise ValueError(f'archive hash mismatch: {symbol}')
        if not set(warmup + window).issubset(raw[symbol].index) or not set(warmup + window).issubset(daily[symbol].index):
            rejected[symbol] = 'incomplete daily history'
            continue
        actions = factors[symbol]
        if not actions.empty:
            action_days = actions.index.astype(str)
            actions = actions.loc[(action_days >= window[0]) & (action_days <= window[-1])]
        if not actions.empty and actions[['stockBonus', 'stockGift', 'allotNum']].ne(0).any().any():
            rejected[symbol] = 'non-cash corporate action'
            continue
        minute = pd.read_csv(source / name, dtype={'time': str}).set_index('time').sort_index()
        minute = minute.loc[minute.index.str[:8].isin(window)]
        group = minute.groupby(minute.index.str[:8], sort=False)
        if not group.close.last().sub(raw[symbol].loc[window].close).abs().le(.011).all():
            rejected[symbol] = 'daily and minute close mismatch'
            continue
        minute = minute.loc[minute.index.str[8:] != '093000']
        ohlc = minute[['open', 'high', 'low', 'close']]
        if (minute.index.tolist() != required or not np.isfinite(ohlc).all().all() or not (ohlc > 0).all().all()
                or not (minute[['volume', 'amount']].groupby(minute.index.str[:8]).sum() > 0).all().all()
                or not np.isfinite(minute[['volume', 'amount']]).all().all()
                or not ohlc.high.ge(ohlc[['open', 'close', 'low']].max(axis=1)).all()
                or not ohlc.low.le(ohlc[['open', 'close', 'high']].min(axis=1)).all()):
            rejected[symbol] = 'incomplete or invalid minute data'
            continue
        prices = daily[symbol].loc[warmup + window, 'close']
        if not prices.gt(0).all():
            rejected[symbol] = 'invalid daily signal prices'
            continue
        dividends = {str(day): amount for day, amount in actions.interest.items()} if not actions.empty else {}
        prior_raw = raw[symbol].close.shift()
        sessions = {day: values for day, values in minute.groupby(minute.index.str[:8], sort=False)}
        stocks[symbol] = (prices, prior_raw, dividends, sessions)
        if len(stocks) == quantity:
            return stocks, window, rejected, hashes
    raise ValueError(f'only {len(stocks)} verified symbols')


def simulate(data, dates, rule, bps, target=None):
    adjusted, prior_raw, dividends, sessions = data
    if target is None and rule != 'hold':
        target = target_exposure(adjusted, rule)
    cash = CAPITAL
    shares = 0
    curve = [CAPITAL]
    marks = {}
    executions = []
    for day in dates:
        dividend = dividends.get(day, 0.)
        cash += shares * dividend * .8
        frame = sessions[day]
        reference = prior_raw.loc[day] - dividend
        wanted = True if target is None else target.loc[day]
        side = int(wanted) - int(shares > 0)
        closes = frame.close.to_numpy()
        if side:
            shown = frame.volume.to_numpy()
            openings = frame.open.to_numpy()
            for i in range(15):
                opening = openings[i + 1]
                if shown[i] <= 0 or shown[i + 1] <= 0 or abs(opening / reference - 1) >= .095:
                    continue
                limit = round(closes[i] * (1 + side * .003), 2)
                price = round(opening * (1 + side * bps / 10000), 2)
                if side * price > side * limit:
                    continue
                qty = shares if side < 0 else int(cash // (limit * 100)) * 100
                while side > 0 and qty and qty * limit + FEE.fee(limit, qty, 'BUY') > cash:
                    qty -= 100
                if not qty or qty > shown[i]:
                    continue
                curve.extend(cash + shares * closes[:i + 1])
                fee = FEE.fee(price, qty, 'BUY' if side > 0 else 'SELL')
                cash -= side * qty * price + fee
                shares += side * qty
                executions.append((frame.index[i], frame.index[i + 1], side * qty, price, fee, cash, shares))
                closes = closes[i + 1:]
                break
        curve.extend(cash + shares * closes)
        marks[day] = curve[-1]
    equity = np.asarray(curve)
    return equity[-1] / CAPITAL - 1, float((1 - equity / np.maximum.accumulate(equity)).max()), marks, executions


def evaluate(stocks, names, dates, rules, bps, fixed_targets=None):
    rows = []
    curves = {}
    fills = []
    for symbol in names:
        for rule in ('hold', *rules):
            target = fixed_targets[symbol] if fixed_targets and rule == 'filtered_ma50' else None
            profit, drawdown, equity, trades = simulate(stocks[symbol], dates, rule, bps, target)
            rows.append((symbol, rule, profit, drawdown, len(trades)))
            curves[(symbol, rule)] = equity
            fills.extend((symbol, rule, *trade) for trade in trades)
    return (pd.DataFrame(rows, columns=['symbol', 'rule', 'net_return', 'drawdown', 'fills']),
            pd.DataFrame(curves), pd.DataFrame(fills, columns=['symbol', 'rule', 'signal_bar', 'fill_bar',
                                                               'shares', 'price', 'fee', 'cash', 'position']))


def report(results, rule):
    strategy = results.loc[results.rule == rule].set_index('symbol')
    hold = results.loc[results.rule == 'hold'].set_index('symbol')
    excess = strategy.net_return - hold.net_return
    return {'mean_return': float(strategy.net_return.mean()), 'hold_return': float(hold.net_return.mean()),
            'mean_excess': float(excess.mean()), 'outperformers': int((excess > 0).sum()),
            'median_drawdown': float(strategy.drawdown.median()), 'hold_drawdown': float(hold.drawdown.median())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=SOURCE)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--breadth-check', action='store_true')
    args = parser.parse_args()
    if args.output is None:
        args.output = OUTPUT / 'breadth' if args.breadth_check else OUTPUT
    args.output.mkdir(parents=True, exist_ok=True)
    stocks, dates, rejected, hashes = load_panel(args.source, 100 if args.breadth_check else 60)
    dev_names = list(stocks)[:20]
    test_names = list(stocks)[60:] if args.breadth_check else list(stocks)[20:60]
    dev = [d for d in dates if d <= '20260529']
    test = [d for d in dates if d >= '20260601']
    (args.output / 'panel.json').write_text(json.dumps(dict(development=dev_names, validation=test_names,
        calendar=dates, rejected=rejected, hashes=hashes), indent=2))
    print('Verified', len(stocks), 'stocks over', len(dates), 'sessions', flush=True)
    targets = None
    development = {}
    if args.breadth_check:
        prices = pd.DataFrame({code: stocks[code][0] for code in dev_names})
        relative = prices.pct_change(20).shift().median(axis=1)
        breadth = prices.apply(lambda close: target_exposure(close, 'close_ma50')).mean(axis=1).rolling(5).mean()
        chosen = 'filtered_ma50'
        targets = {code: filtered_exposure(stocks[code][0], breadth, relative) for code in test_names}
    else:
        train, _, _ = evaluate(stocks, dev_names, dev, CANDIDATES, 5)
        train.to_csv(args.output / 'development.csv', index=False)
        development = {rule: report(train, rule) for rule in CANDIDATES}
        chosen = max(CANDIDATES, key=lambda r: development[r]['mean_excess'])
        print('Development', chosen, development, flush=True)
    validation = {}
    for slip in (5, 10):
        result, equity, trades = evaluate(stocks, test_names, test, (chosen,), slip, targets)
        result.to_csv(args.output / f'validation_{slip}bps.csv', index=False)
        trades.to_csv(args.output / f'fills_{slip}bps.csv', index=False)
        equity.to_csv(args.output / f'equity_{slip}bps.csv')
        metrics = report(result, chosen)
        delta = (equity.xs(chosen, level=1, axis=1).mean(axis=1) - equity.xs('hold', level=1, axis=1).mean(axis=1)) / CAPITAL
        delta.index = pd.to_datetime(delta.index, format='%Y%m%d')
        weekly = delta.resample('W-FRI').last().diff()
        weekly.iloc[0] = delta.resample('W-FRI').last().iloc[0]
        rng = np.random.default_rng(63536)
        values = weekly.to_numpy()
        blocks = rng.integers(0, len(values) - 2, size=(5000, int(np.ceil(len(values) / 3))))
        sample = values[(blocks[:, :, None] + np.arange(3)).reshape(5000, -1)[:, :len(values)]]
        metrics['weekly_block_95pct'] = np.quantile(sample.sum(axis=1), [.025, .975]).tolist()
        metrics['passes_point_estimate'] = (metrics['mean_return'] > 0 and metrics['mean_excess'] > 0
            and metrics['outperformers'] >= len(test_names) / 2 and metrics['median_drawdown'] <= metrics['hold_drawdown'])
        validation[slip] = metrics
    summary = {'chosen': chosen, 'development': development, 'validation': validation}
    (args.output / 'result.json').write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
