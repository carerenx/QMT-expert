"""Audit FIFO cash-dividend tax on a fixed historical order path, offline only.

    python -m Stragety.ArchiveRotation.audit_dividend_cash_tax --result-dir output/analysis/archive_rotation/v13_distribution_gross_possible --events output/analysis/archive_rotation/distribution_candidates_possible.json

Only 2020+ secondary-market purchases starting from an empty account are used.
Tax lots follow each issuer's daily net share change, not individual fills.
Quarantine issuers with held share distributions: their lot dates need separate
verification. Month-end follows the CSRC/ChinaClear Q10 example; a missing
leap-year anniversary remains unresolved. This uses2020+ trade records only.
This audit does not change trades/cash or establish an after-tax strategy return.
See StrategicResearchDirectionsAndEffectivenessRecords.md for sources and limits.
"""

import argparse
from calendar import monthrange
from datetime import datetime
from decimal import Decimal
import hashlib
import json
from pathlib import Path

import pandas as pd

from Stragety.ArchiveRotation.date_scope import validate_days


def cash_tax_rate(acquired, sold):
    """2015 policy rates; exact anniversaries remain in the higher-rate bracket."""
    validate_days([acquired, sold])
    bought = datetime.strptime(str(acquired), '%Y%m%d').date()
    disposal = datetime.strptime(str(sold), '%Y%m%d').date()
    if disposal <= bought:
        raise ValueError('a disposal must follow acquisition')
    month_year = bought.year + (bought.month == 12)
    month_number = bought.month % 12 + 1
    leap_day = bought.month == 2 and bought.day == 29
    if leap_day and disposal.year > bought.year:
        raise ValueError('unverified missing calendar anniversary')
    if not leap_day and disposal > bought.replace(year=bought.year + 1):
        return Decimal('0')
    # CSRC/ChinaClear Q10 explicitly groups January28-31 through February end.
    month_boundary = bought.replace(year=month_year, month=month_number,
                                    day=min(bought.day, monthrange(month_year, month_number)[1]))
    if disposal <= month_boundary:
        return Decimal('.2')
    return Decimal('.1')


def audit_cash_tax(nav, orders, movements, candidates):
    validate_days(nav.day)
    if len(orders):
        validate_days(orders.day)
    days = set(nav.day)
    if not set(orders.day).issubset(days):
        raise ValueError('orders outside account sessions')
    ex_events = [event for event in movements if event['kind'] == 'ex_rights']
    if len({(event['code'], event['ex_day']) for event in ex_events}) != len(ex_events):
        raise ValueError('duplicate held distribution event')
    quarantine = {event['code'] for event in ex_events if event['new_shares']}
    eligible = [event for event in ex_events if event['code'] not in quarantine]
    source_map = {}
    for event in candidates:
        key = (event['code'], event['ex_day'])
        if key in source_map:
            raise ValueError('ambiguous source event')
        source_map[key] = event
    records = {}
    for event in eligible:
        source = source_map[event['code'], event['ex_day']]
        validate_days([source['record_day'], source['ex_day']])
        if source['record_day'] not in days or source['ex_day'] not in days or source['record_day'] >= source['ex_day']:
            raise ValueError('record date outside account sessions or invalid')
        records.setdefault(source['record_day'], []).append((event, source))
    lots = {}
    charges = []
    unresolved = []
    order_days = dict(tuple(orders.groupby('day')))
    for day in nav.day:
        trades = order_days.get(day)
        if trades is not None:
            daily_net = trades.groupby('code', sort=False, as_index=False)['signed_shares'].sum()
            for order in daily_net.itertuples(index=False):
                if order.code in quarantine:
                    continue
                inventory = lots.setdefault(order.code, [])
                if order.signed_shares > 0:
                    inventory.append(dict(acquired=int(day), shares=int(order.signed_shares), rights=[]))
                    continue
                remaining = int(-order.signed_shares)
                while remaining:
                    if not inventory:
                        raise ValueError('FIFO sale exceeds inventory')
                    lot = inventory[0]
                    shares = min(remaining, lot['shares'])
                    for ex_day, per_share in lot['rights']:
                        income = shares * per_share
                        entry = dict(day=int(day), code=order.code, acquired=lot['acquired'],
                                     shares=shares, ex_day=ex_day, gross_cash=str(income))
                        try:
                            rate = cash_tax_rate(lot['acquired'], int(day))
                        except ValueError as error:
                            if 'missing calendar anniversary' not in str(error):
                                raise
                            entry['reason'] = str(error)
                            unresolved.append(entry)
                        else:
                            entry['rate'] = str(rate)
                            entry['tax_unrounded'] = str(income * rate)
                            charges.append(entry)
                    remaining -= shares
                    lot['shares'] -= shares
                    if not lot['shares']:
                        inventory.pop(0)
        for event, source in records.get(day, []):
            inventory = lots.get(event['code'], [])
            shares = sum(lot['shares'] for lot in inventory)
            per_share = Decimal(str(source['gross_cash_per_share']))
            if shares != event['recorded_shares'] or abs(
                    shares * per_share - Decimal(str(event['gross_cash']))) > Decimal('.000001'):
                raise ValueError('FIFO record-date rights disagree with distribution audit')
            for lot in inventory:
                lot['rights'].append((event['ex_day'], per_share))
    outstanding = sum((lot['shares'] * per_share for inventory in lots.values() for lot in inventory
                       for _, per_share in lot['rights']), Decimal('0'))
    known_tax = sum((Decimal(entry['tax_unrounded']) for entry in charges), Decimal('0'))
    unknown_income = sum((Decimal(entry['gross_cash']) for entry in unresolved), Decimal('0'))
    quarantined = [event for event in ex_events if event['code'] in quarantine]
    quarantined_cash = sum((Decimal(str(event['gross_cash'])) for event in quarantined), Decimal('0'))
    eligible_cash = sum((Decimal(str(event['gross_cash'])) for event in eligible), Decimal('0'))
    consumed = sum((Decimal(entry['gross_cash']) for entry in charges), Decimal('0')) + unknown_income
    if abs(eligible_cash - consumed - outstanding) > Decimal('.000001'):
        raise ValueError('cash rights not conserved through FIFO disposals')
    return dict(start=int(nav.day.min()), end=int(nav.day.max()),
                method='fixed_order_path_daily_net_partial_cash_dividend_tax_audit',
                eligible_events=len(eligible), eligible_gross_cash=str(eligible_cash),
                known_assessed_tax_unrounded=str(known_tax),
                unresolved_calendar_income=str(unknown_income),
                unsold_lot_dividend_income=str(outstanding),
                quarantined_codes=sorted(quarantine), quarantined_events=quarantined,
                quarantined_gross_cash=str(quarantined_cash),
                cash_tax_lower_bound_unrounded=str(known_tax),
                cash_tax_upper_bound_unrounded=str(known_tax + Decimal('.2') * (
                    unknown_income + outstanding + quarantined_cash)),
                # This range covers cash dividends only, not unclassified share income.
                share_income_tax_verified=False, broker_rounding_verified=False,
                cash_replay_adjusted=False, after_tax_performance_verified=False,
                charges=charges, unresolved_calendar=unresolved)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--result-dir', type=Path, required=True)
    parser.add_argument('--events', type=Path, required=True)
    args = parser.parse_args()
    candidates = json.loads(args.events.read_text(encoding='utf-8'))['candidates']
    results = json.loads((args.result_dir / 'continuous.json').read_text(encoding='utf-8'))
    reports = []
    for result in results:
        if result.get('return_basis') != 'fees_paid_gross_distributions_tax_unsettled':
            raise ValueError('expected the scheduled gross-rights diagnostic account')
        scenario = 'stress' if result['strict_limits'] else 'standard'
        stem = f'continuous_{result["rule"]}_{scenario}'
        nav = pd.read_csv(args.result_dir / f'{stem}_equity.csv')
        orders = pd.read_csv(args.result_dir / f'{stem}_orders.csv')
        report = audit_cash_tax(nav, orders, result['distributions'], candidates)
        report['scenario'] = scenario
        report['input_sha256'] = {
            str(path): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (args.events, args.result_dir / 'continuous.json',
                         args.result_dir / f'{stem}_equity.csv', args.result_dir / f'{stem}_orders.csv')}
        reports.append(report)
        print(scenario, json.dumps({key: value for key, value in report.items()
                                   if key not in ('charges', 'unresolved_calendar', 'quarantined_events', 'input_sha256')}))
    (args.result_dir / 'cash_dividend_daily_net_tax_audit.json').write_text(
        json.dumps(reports, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
