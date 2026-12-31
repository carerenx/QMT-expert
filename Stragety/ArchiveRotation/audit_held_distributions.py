"""Audit held reference changes against offline action maps; never settle them.

    python -m Stragety.ArchiveRotation.audit_held_distributions --reference output/analysis/archive_rotation/daily_reference --actions output/analysis/csi1000_independent_20261027/corporate_actions.json --result-dir output/analysis/archive_rotation/v13 --stage continuous --rule weight_equal

Only post-2020 quotes/events are interpreted. Inventory is sampled BEFORE
that day's orders, not assumed to be record-date entitlement. Reference-gap
value and archived pretax distributions are diagnostics, not credited cash.
Official field units: https://dict.thinktrader.net/nativeApi/xtdata.html
See StrategicResearchDirectionsAndEffectivenessRecords.md for limitations.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_DAY, validate_days
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


def read_actions(path, end):
    raw = path.read_bytes()
    archive = json.loads(raw)
    maps = {key[-2:].lower() + key[:6] for key in archive}
    events = {}
    fields = ('interest', 'bonus', 'gift', 'allot', 'allot_price', 'reform')
    for code, rows in archive.items():
        symbol = code[-2:].lower() + code[:6]
        for row in rows:
            day = int(row['date'])
            if not MIN_DAY <= day <= end:
                continue
            values = {key: float(row[key]) for key in fields}
            if not all(np.isfinite(value) for value in values.values()):
                raise ValueError('nonfinite action: ' + code)
            key = (day, symbol)
            if key in events:
                raise ValueError('duplicate action: ' + code)
            events[key] = values
    return maps, events, hashlib.sha256(raw).hexdigest()


def audit(nav, orders, reference, maps, events, writeoffs):
    validate_days(nav.day)
    validate_days(orders.day)
    validate_days(reference.day)
    reference = reference.sort_values(['code', 'day']).copy()
    reference['prior_close'] = reference.groupby('code').daily_ref_close.shift()
    codes = set(orders.code)
    reference = reference.loc[reference.code.isin(codes)]
    by_day = {day: group.set_index('code') for day, group in reference.groupby('day')}
    trades = dict(tuple(orders.groupby('day')))
    removed = {}
    for day, code, _ in writeoffs:
        removed.setdefault(day, set()).add(code)
    inventory = {}
    records = []
    missing_reference = 0
    held_stock_days = 0
    for day in nav.day:
        today = by_day.get(day)
        for code, shares in inventory.items():
            held_stock_days += 1
            if today is None or code not in today.index:
                missing_reference += 1
                continue
            row = today.loc[code]
            gap = row.prior_close - row.execution_preclose
            if not np.isfinite(gap) or round(abs(gap), 4) < .009:
                continue
            event = events.get((day, code))
            expected = None
            if event and not event['reform']:
                ratio = 1 + event['bonus'] + event['gift'] + event['allot']
                if ratio > 0:
                    expected = float((row.prior_close - event['interest']
                                      + event['allot'] * event['allot_price']) / ratio)
            records.append(dict(day=int(day), code=code, prior_shares=int(shares),
                                prior_close=float(row.prior_close), reference=float(row.execution_preclose),
                                reference_gap_value=float(shares * gap),
                                archive_status='event' if event else ('map_no_event' if code in maps else 'no_map'),
                                archived_action=event, expected_reference=expected,
                                reference_matches=None if expected is None else bool(abs(expected - row.execution_preclose) <= .011)))
        if day in trades:
            for order in trades[day].itertuples(index=False):
                inventory[order.code] = inventory.get(order.code, 0) + order.signed_shares
                if inventory[order.code] < 0:
                    raise ValueError('negative reconstructed holding')
                if inventory[order.code] == 0:
                    del inventory[order.code]
        for code in removed.get(day, set()):
            inventory.pop(code, None)
    return dict(traded_codes=len(codes), codes_with_archive_map=len(codes & maps),
                held_stock_days=held_stock_days, missing_reference_stock_days=missing_reference,
                held_reference_changes=len(records), matched_archived_events=sum(r['archive_status'] == 'event' for r in records),
                positive_reference_gap_value=sum(max(0, r['reference_gap_value']) for r in records),
                negative_reference_gap_value=sum(min(0, r['reference_gap_value']) for r in records),
                verified_settlement_events=0, events=records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--actions', type=Path, required=True)
    parser.add_argument('--result-dir', type=Path, required=True)
    parser.add_argument('--stage', choices=('development', 'continuous'), default='continuous')
    parser.add_argument('--rule', required=True)
    args = parser.parse_args()
    results = json.loads((args.result_dir / f'{args.stage}.json').read_text(encoding='utf-8'))
    reports = []
    for result in results:
        if result['rule'] != args.rule or result['strict_limits']:
            continue
        stem = f'{result["split"]}_{args.rule}_standard'
        nav = pd.read_csv(args.result_dir / f'{stem}_equity.csv')
        orders = pd.read_csv(args.result_dir / f'{stem}_orders.csv')
        reference = read_reference(args.reference, range(int(nav.day.min()) // 10000,
                                                         int(nav.day.max()) // 10000 + 1))
        maps, events, digest = read_actions(args.actions, int(nav.day.max()))
        report = audit(nav, orders, reference, maps, events, result['missing_writeoffs'])
        report.update(rule=args.rule, split=result['split'], source=str(args.actions), source_sha256=digest,
                      limitations='Ex-date coverage only; no record/payment/share-delivery dates or tax settlement.')
        reports.append(report)
        print(json.dumps({key: value for key, value in report.items() if key != 'events'}), flush=True)
    (args.result_dir / f'{args.rule}_held_distributions.json').write_text(
        json.dumps(reports, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
