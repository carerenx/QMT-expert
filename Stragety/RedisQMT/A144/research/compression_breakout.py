"""Historical membership daily diagnostic. No broker connection."""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from ..A144_v18_CompressionBreakout import features

ROOT = Path(__file__).resolve().parents[4]
DATA = ROOT / 'output/analysis/a144_mainboard_pool_20261019'
CAPITAL = 90000.
START = '20251010'
END = '20261009'


def prepare():
    membership = DATA / 'csi500_mainboard_daily_features.parquet'
    members = pd.read_parquet(membership, columns=['date', 'code', 'member'])
    sessions = sorted(members.date.unique())
    if len(sessions) != 242 or (sessions[0], sessions[-1]) != (START, END):
        raise ValueError('Unexpected original historical calendar')
    tradeable = members.loc[members.member].groupby('date').code.agg(set).to_dict()
    codes = set().union(*tradeable.values())
    keys = ('open', 'high', 'low', 'close', 'amount', 'volume')
    signal, actual, files = {}, {}, [membership]
    for path in sorted(DATA.glob('daily_*_front.pkl')):
        batch = pd.read_pickle(path)
        subset = codes & batch.keys()
        if not subset:
            continue
        raw_path = path.with_name(path.name.replace('_front.pkl', '_none.pkl'))
        raw = pd.read_pickle(raw_path)
        files.extend((path, raw_path))
        for code in subset:
            frame = batch[code].loc[:, list(keys)].sort_index().copy()
            frame.index = frame.index.astype(str).str[:8]
            frame = frame.loc[(frame.close > 0) & (frame.open > 0)]
            signal[code] = features(frame)
            real = raw[code].sort_index().copy()
            real.index = real.index.astype(str).str[:8]
            actual[code] = real
    if set(signal) != codes or any(len(tradeable[day]) < 350 for day in sessions):
        raise ValueError('Incomplete frozen membership or daily panel')
    signals = {day: [] for day in sessions}
    for code in sorted(codes):
        for day, row in signal[code].loc[START:END].loc[lambda frame: frame.breakout].iterrows():
            if code in tradeable[day]:
                signals[day].append((code, float(row.momentum), bool(row.compressed)))
    for rows in signals.values():
        rows.sort(key=lambda row: (-row[1], row[0]))
    hashes = {}
    for path in (*files, Path(__file__), Path(features.__code__.co_filename)):
        with path.open('rb') as stream:
            hashes[str(path.relative_to(ROOT))] = hashlib.file_digest(stream, 'sha256').hexdigest()
    return sessions, signal, actual, signals, hashes, tradeable


def run(dataset, days, require_compression, slip, path):
    _, signal, actual, signals, hashes, tradeable = dataset
    positions, exits, buys, fills, curve = {}, set(), [], [], []
    cash = CAPITAL
    skips = {'untradeable_buy': 0, 'untradeable_sell_attempts': 0}
    for number, day in enumerate(days):
        for code in sorted(exits):
            if day not in signal[code].index or day not in actual[code].index or actual[code].at[day, 'volume'] <= 0:
                skips['untradeable_sell_attempts'] += 1
                continue
            qty = positions[code]['quantity']
            price = signal[code].at[day, 'open'] * (1 - slip)
            fee = max(5., qty * price * .00126)
            cash += qty * price - fee
            fills.append(dict(date=day, code=code, quantity=-qty, price=price, fee=fee))
            del positions[code]
        exits.intersection_update(positions)
        opening_value = cash + sum(p['quantity'] * (float(signal[code].at[day, 'open'])
            if day in signal[code].index else p['last']) for code, p in positions.items())
        available = max(0, 3 - len(positions))
        for code in buys:
            if not available:
                break
            if code in positions:
                continue
            if (code not in tradeable[day] or day not in signal[code].index or day not in actual[code].index
                    or actual[code].at[day, 'volume'] <= 0):
                skips['untradeable_buy'] += 1
                continue
            price = float(signal[code].at[day, 'open']) * (1 + slip)
            # Fractional adjusted shares are a research ledger. No order-book or lot claim.
            budget = min(cash, opening_value / 3)
            quantity = min((budget - 5) / price, budget / (price * 1.00076))
            if quantity <= 0:
                continue
            fee = max(5., quantity * price * .00076)
            cash -= quantity * price + fee
            positions[code] = dict(quantity=quantity, peak=price, last=price, opened=number)
            fills.append(dict(date=day, code=code, quantity=quantity, price=price, fee=fee))
            available -= 1
        for code, position in positions.items():
            if day not in signal[code].index or day not in actual[code].index or actual[code].at[day, 'volume'] <= 0:
                continue
            row = signal[code].loc[day]
            position['last'] = float(row.close)
            position['peak'] = max(position['peak'], position['last'])
            if (row.close < row.ma20 or row.close < position['peak'] - 2 * row.atr
                    or number - position['opened'] >= 9):
                exits.add(code)
        mark = cash + sum(p['quantity'] * p['last'] for p in positions.values())
        curve.append(dict(date=day,cash=cash,equity=mark))
        buys = [code for code, _, compressed in signals[day]
                if (compressed or not require_compression) and code not in positions]
    values = pd.Series([CAPITAL] + [row['equity'] for row in curve])
    assert abs(cash - (CAPITAL - sum(row['quantity']*row['price']+row['fee'] for row in fills))) < 1e-5
    assert abs(values.iloc[-1] - mark) < 1e-6
    assert values.gt(0).all()
    result = dict(kind='daily diagnosis only', start=days[0], end=days[-1], sessions=len(days),
                  net_return=(mark/CAPITAL-1), max_daily_drawdown=float((1-values/values.cummax()).max()),
                  fees=sum(row['fee'] for row in fills), fills=len(fills), ending_equity=mark,
                  skips=skips, compression=require_compression, slip=slip, input_hashes=hashes,
                  bought_codes=sorted({row['code'] for row in fills if row['quantity'] > 0}))
    path.mkdir(parents=True, exist_ok=False)
    (path/'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    pd.DataFrame(fills).to_csv(path/'fills.csv', index=False)
    pd.DataFrame(curve).to_csv(path/'equity.csv', index=False)
    print(path.name, result['net_return'], result['max_daily_drawdown'], len(fills), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    dataset = prepare()
    days = dataset[0]
    experiments = [('control', days, False, .001), ('compression', days, True, .001),
                   ('compression_stress', days, True, .003)]
    for part, subset in [('first', days[:121]), ('second', days[121:])]:
        experiments.extend(((part+'_control',subset,False,.001), (part+'_compression',subset,True,.001)))
    for name, selected, required, slip in experiments:
        run(dataset, selected, required, slip, args.output/name)


if __name__ == '__main__':
    main()
