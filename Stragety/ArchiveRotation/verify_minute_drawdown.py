"""Reprice synchronized minute closes, including cash and unlisted-share rights.

Offline check (add --stress for the stressed execution account):
    python -m Stragety.ArchiveRotation.verify_minute_drawdown --cache output/analysis/archive_rotation/supplemented_2020 --primary-cache output/analysis/archive_rotation/minute_cache --result-dir output/analysis/archive_rotation/v13_distribution_gross_possible --stage continuous --split continuous --rule weight_equal

Reconcile every session's cash and closing NAV; report minute drawdown.
Use each order's minute when supplied; legacy orders use 09:32/09:33.
This does not settle dividend taxes. See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import validate_days
from Stragety.ArchiveRotation.prepare_minutes import REGULAR_MINUTES


def load_marks(source, codes, valid_days):
    result = {}
    with ExitStack() as stack:
        bundle = stack.enter_context(ZipFile(source)) if source.is_file() else None
        members = {Path(name).name: name for name in bundle.namelist()} if bundle else {}
        for code in sorted(codes):
            if not valid_days.get(code):
                continue
            name = f'{code}_{str(valid_days[code][0])[:4]}.txt'
            handle = bundle.open(members[name]) if bundle else (source / name).open('rb')
            with handle:
                frame = pd.read_csv(handle, header=0,
                                    names=('code', 'day', 'minute', 'open', 'high', 'low', 'close', 'volume'),
                                    usecols=['day', 'minute', 'close'])
            frame = frame.loc[frame.day.isin(valid_days[code]) & (frame.minute != 930)]
            aligned = frame.pivot(index='day', columns='minute', values='close').reindex(
                index=valid_days[code], columns=REGULAR_MINUTES)
            if not np.isfinite(aligned.to_numpy()).all():
                raise ValueError(f'archive no longer matches verified cache for {code}')
            for day, values in zip(aligned.index, aligned.to_numpy()):
                result[(day, code)] = values
    return result


def reprice(nav, orders, writeoffs, marks_by_day, capital, distributions=None):
    validate_days(nav.day)
    held = {}
    cash_rights = {}
    share_rights = {}
    last_price = {}
    cash = capital
    peak = capital
    drawdown = 0.0
    worst_minute = None
    order_days = dict(tuple(orders.groupby('day')))
    movements = {}
    for event in distributions or []:
        validate_days([event['day'], event['ex_day']])
        movements.setdefault(event['day'], []).append(event)
    if not set(movements).issubset(set(nav.day)):
        raise ValueError('distribution movement lies outside account sessions')
    for row in nav.itertuples(index=False):
        day = row.day
        day_orders = order_days.get(day)
        for event in movements.get(day, []):
            code = event['code']
            key = (code, event['ex_day'])
            if event['kind'] == 'ex_rights':
                if key in cash_rights or key in share_rights:
                    raise ValueError(f'duplicate ex-rights movement: {key}')
                cash_rights[key] = event['gross_cash']
                share_rights[key] = event['new_shares']
                last_price[code] = event['reference']
            elif event['kind'] == 'scheduled_gross_payment':
                amount = cash_rights.pop(key)
                if not np.isclose(amount, event['cash'], rtol=0, atol=0.005):
                    raise ValueError(f'cash distribution differs: {key}')
                cash += amount
            elif event['kind'] == 'scheduled_shares_listed':
                shares = share_rights.pop(key)
                if shares != event['shares']:
                    raise ValueError(f'share distribution differs: {key}')
                held[code] = held.get(code, 0) + shares
            else:
                raise ValueError(f'unknown distribution movement: {event["kind"]}')
        assets = dict(held)
        for (code, _), shares in share_rights.items():
            if shares:
                assets[code] = assets.get(code, 0) + shares
        nav_path = np.full(len(REGULAR_MINUTES), cash + sum(cash_rights.values()), dtype=float)
        for code, shares in assets.items():
            prices = marks_by_day.get((day, code))
            nav_path += shares * (prices if prices is not None else last_price[code])
        if day_orders is not None:
            for order in day_orders.itertuples(index=False):
                sign = order.signed_shares
                offset = (REGULAR_MINUTES.index(order.minute) if hasattr(order, 'minute')
                          else 1 if sign < 0 else 2)
                change = -sign * order.price - order.fee
                cash += change
                nav_path[offset:] += change + sign * marks_by_day[(day, order.code)][offset:]
                held[order.code] = held.get(order.code, 0) + sign
        for code in list(held):
            if (day, code) in writeoffs:
                nav_path[-1] -= held.pop(code) * last_price.pop(code)
            elif held[code] == 0:
                del held[code]
        remaining = set(held) | {code for (code, _), shares in share_rights.items() if shares}
        for code in remaining:
            if (day, code) in marks_by_day:
                last_price[code] = marks_by_day[day, code][-1]
        for code in set(last_price) - remaining:
            del last_price[code]
        if not np.isclose(nav_path[-1], row.equity, rtol=0, atol=0.005):
            raise ValueError(f'minute and daily NAV differ on {day}: {nav_path[-1]} vs {row.equity}')
        if not np.isclose(cash, row.cash, rtol=0, atol=0.005):
            raise ValueError(f'minute and daily cash differ on {day}')
        peak_path = np.maximum.accumulate(np.r_[peak, nav_path])[1:]
        losses = 1 - nav_path / peak_path
        worst = int(losses.argmax())
        if losses[worst] > drawdown:
            drawdown = float(losses[worst])
            worst_minute = [int(day), REGULAR_MINUTES[worst]]
        peak = float(peak_path[-1])
    return {'minute_max_drawdown': drawdown, 'drawdown_minute': worst_minute,
            'marked_sessions': len(nav), 'final_equity': float(nav.equity.iloc[-1])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--primary-cache', type=Path)
    parser.add_argument('--result-dir', type=Path, required=True)
    parser.add_argument('--stage', choices=('development', 'holdout', 'assessment', 'continuous', 'train', 'validation', 'forward2026', 'continuous2026'),
                        default='development')
    parser.add_argument('--split', required=True)
    parser.add_argument('--rule', required=True)
    parser.add_argument('--stress', action='store_true')
    parser.add_argument('--capital', type=float, default=100_000)
    args = parser.parse_args()

    results = json.loads((args.result_dir / f'{args.stage}.json').read_text(encoding='utf-8'))
    result, = [row for row in results if row['split'] == args.split and row['rule'] == args.rule
               and row['strict_limits'] == args.stress]
    stem = f'{args.split}_{args.rule}_{"stress" if args.stress else "standard"}'
    nav = pd.read_csv(args.result_dir / f'{stem}_equity.csv')
    validate_days(nav.day)
    orders = pd.read_csv(args.result_dir / f'{stem}_orders.csv')
    codes = set(orders.code)
    codes.update(event['code'] for event in result.get('distributions', []))
    marks = {}
    for year in sorted(set(nav.day // 10000)):
        cache = args.cache
        if not (cache / f'{year}.json').exists() and args.primary_cache:
            cache = args.primary_cache
        summary = json.loads((cache / f'{year}.json').read_text(encoding='utf-8'))
        dates = pd.read_parquet(cache / f'{year}.parquet', columns=['day', 'code'])
        dates = dates.loc[dates.code.isin(codes) & dates.day.isin(nav.day)]
        supplemental = codes.intersection(summary.get('supplement_codes', []))
        primary_dates = dates.loc[~dates.code.isin(supplemental)]
        valid = {code: group.day.tolist() for code, group in primary_dates.groupby('code')}
        marks.update(load_marks(Path(summary['source']), codes - supplemental, valid))
        if supplemental:
            extra = pd.read_parquet(cache / f'{year}.marks.parquet',
                                    filters=[('code', 'in', sorted(supplemental))])
            expected = set(dates.loc[dates.code.isin(supplemental), ['day', 'code']]
                           .itertuples(index=False, name=None))
            selected = extra.loc[extra.day.isin(nav.day)]
            values = {(row.day, row.code): row.closes for row in selected.itertuples(index=False)}
            if len(values) != len(selected) or expected != values.keys() or any(
                    len(close) != len(REGULAR_MINUTES) or not np.isfinite(close).all()
                    for close in values.values()):
                raise ValueError(f'supplementary marks disagree with execution rows for {year}')
            marks.update(values)
    writeoffs = {(day, code) for day, code, _ in result['missing_writeoffs']}
    verified = reprice(nav, orders, writeoffs, marks, args.capital,
                       result.get('distributions'))
    if 'return_basis' in result:
        verified['return_basis'] = result['return_basis']
        verified['taxes_settled'] = result['taxes_settled']
    report = json.dumps(verified, indent=2)
    (args.result_dir / f'{stem}_minute_drawdown.json').write_text(report, encoding='utf-8')
    print(report)


if __name__ == '__main__':
    main()
