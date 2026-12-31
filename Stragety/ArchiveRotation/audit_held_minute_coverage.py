"""Check every held asset/session against verified minute rows and daily status.

    python -m Stragety.ArchiveRotation.audit_held_minute_coverage --result-dir output/analysis/archive_rotation/v21 --stage train --cache output/analysis/archive_rotation/minute_cache --supplement output/analysis/archive_rotation/supplemented_2020 --daily-reference output/analysis/archive_rotation/daily_reference

Offline check only. A stale mark reconciling to daily NAV is not proof that
an actively traded held stock had minute coverage. Include unlisted shares,
entry/exit sessions and positions later written off. Only 2020+ data are read.
See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

import argparse
import json
from pathlib import Path

import pandas as pd

from Stragety.ArchiveRotation.date_scope import validate_days, validate_years


def audit(nav, orders, result, quotes, reference):
    validate_days(nav.day)
    if len(orders):
        validate_days(orders.day)
    held = {}
    pending = {}
    movements = {}
    for entry in result.get('distributions', []):
        movements.setdefault(entry['day'], []).append(entry)
    trades = dict(tuple(orders.groupby('day')))
    writeoffs = {(day, code): shares for day, code, shares in result['missing_writeoffs']}
    missing = []
    required = 0
    covered = 0
    suspensions = 0
    for day in nav.day:
        for entry in movements.get(day, []):
            key = (entry['code'], entry['ex_day'])
            if entry['kind'] == 'ex_rights':
                pending[key] = entry['new_shares']
            elif entry['kind'] == 'scheduled_shares_listed':
                shares = pending.pop(key)
                if shares != entry['shares']:
                    raise ValueError('listed share quantity mismatch')
                held[entry['code']] = held.get(entry['code'], 0) + shares
        needed = set(held) | {code for (code, _), shares in pending.items() if shares}
        today_orders = trades.get(day)
        if today_orders is not None:
            needed.update(today_orders.code)
            for order in today_orders.itertuples(index=False):
                held[order.code] = held.get(order.code, 0) + order.signed_shares
                if held[order.code] < 0:
                    raise ValueError('negative inventory')
                if not held[order.code]:
                    del held[order.code]
        for code in sorted(needed):
            required += 1
            key = (int(day), code)
            if key in quotes:
                covered += 1
                continue
            status = reference.get(key)
            if status == 0:
                suspensions += 1
            else:
                missing.append(dict(day=int(day), code=code,
                                    reason='active_without_verified_minutes' if status == 1
                                    else 'missing_daily_status'))
        for code in list(held):
            if (day, code) in writeoffs:
                if held[code] != writeoffs[day, code]:
                    raise ValueError('writeoff quantity mismatch')
                del held[code]
    return dict(start=int(nav.day.min()), end=int(nav.day.max()), sessions=len(nav),
                required_asset_stock_days=required, verified_minute_stock_days=covered,
                confirmed_suspension_stock_days=suspensions,
                unresolved_stock_days=len(missing),
                complete_for_held_minute_marking=not missing, missing=missing)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--result-dir', type=Path, required=True)
    parser.add_argument('--stage', required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    parser.add_argument('--daily-reference', type=Path, required=True)
    args = parser.parse_args()
    results = json.loads((args.result_dir / f'{args.stage}.json').read_text(encoding='utf-8'))
    accounts = []
    codes = set()
    years = set()
    for result in results:
        stem = f'{result["split"]}_{result["rule"]}_{"stress" if result["strict_limits"] else "standard"}'
        nav = pd.read_csv(args.result_dir / f'{stem}_equity.csv')
        validate_days(nav.day)
        orders = pd.read_csv(args.result_dir / f'{stem}_orders.csv')
        codes.update(orders.code)
        codes.update(entry['code'] for entry in result.get('distributions', []))
        years.update(nav.day // 10000)
        accounts.append((stem, result, nav, orders))
    validate_years(years)
    quotes = set()
    reference = {}
    for year in sorted(years):
        if not codes:
            continue
        cache = args.supplement if args.supplement and (args.supplement / f'{year}.json').exists() else args.cache
        frame = pd.read_parquet(cache / f'{year}.parquet', columns=['day', 'code'],
                                filters=[('code', 'in', sorted(codes))])
        validate_days(frame.day)
        quotes.update(frame.itertuples(index=False, name=None))
        status = pd.read_parquet(args.daily_reference / f'{year}.parquet',
                                 columns=['day', 'code', 'trading'], filters=[('code', 'in', sorted(codes))])
        validate_days(status.day)
        reference.update({(row.day, row.code): row.trading for row in status.itertuples(index=False)})
    reports = []
    for stem, result, nav, orders in accounts:
        report = audit(nav, orders, result, quotes, reference)
        report['account'] = stem
        reports.append(report)
        print(stem, 'unresolved_stock_days=', report['unresolved_stock_days'], flush=True)
    (args.result_dir / f'{args.stage}_held_minute_coverage.json').write_text(
        json.dumps(reports, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
