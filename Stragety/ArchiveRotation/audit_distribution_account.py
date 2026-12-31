"""Independently reconcile gross-rights account flows with cached close marks.

    python -m Stragety.ArchiveRotation.audit_distribution_account --result-dir output/analysis/archive_rotation/v13_distribution_gross_possible --events output/analysis/archive_rotation/distribution_candidates_possible.json --cache output/analysis/archive_rotation/minute_cache --supplement output/analysis/archive_rotation/supplemented_2020

Check record-date inventory, source nominal rights, listing/payment timing,
cash flows and every daily NAV. This is not a minute-drawdown or tax audit.
"""

import argparse
from decimal import Decimal
import json
import math
from pathlib import Path

import pandas as pd

from Stragety.ArchiveRotation.date_scope import validate_days


def allocated_shares(nominal, movement, scenario='reject'):
    if nominal == nominal.to_integral_value():
        if nominal != movement['new_shares']:
            raise ValueError('logged shares differ from integral entitlement')
        return int(nominal)
    if (scenario not in ('floor', 'ceiling')
            or movement.get('fractional_allocation_scenario') != scenario
            or movement.get('actual_fractional_allocation_verified') is not False
            or Decimal(movement.get('unrounded_new_shares', 'NaN')) != nominal):
        raise ValueError('fractional allocation lacks explicit matching assumption')
    assumed = math.floor(nominal) if scenario == 'floor' else math.ceil(nominal)
    if movement['new_shares'] != assumed:
        raise ValueError('fractional allocation differs from stated scenario')
    return assumed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--result-dir', type=Path, required=True)
    parser.add_argument('--events', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    parser.add_argument('--stage', default='continuous')
    args = parser.parse_args()
    sources = json.loads(args.events.read_text(encoding='utf-8'))['candidates']
    source_map = {(event['ex_day'], event['code']): event for event in sources}
    if len(source_map) != len(sources):
        raise ValueError('ambiguous source events')
    reports = []
    for result in json.loads((args.result_dir / f'{args.stage}.json').read_text(encoding='utf-8')):
        if result['return_basis'] != 'fees_paid_gross_distributions_tax_unsettled' or result['missing_writeoffs']:
            raise ValueError('audit requires gross account without unknown writeoffs')
        stem = f'{result["split"]}_{result["rule"]}_{"stress" if result["strict_limits"] else "standard"}'
        nav = pd.read_csv(args.result_dir / f'{stem}_equity.csv')
        trades = pd.read_csv(args.result_dir / f'{stem}_orders.csv')
        validate_days(nav.day)
        validate_days(trades.day)
        codes = set(trades.code)
        marks_by_day = {}
        for year in sorted(set(nav.day // 10000)):
            if not codes:
                continue
            cache = args.supplement if args.supplement and (args.supplement / f'{year}.json').exists() else args.cache
            frame = pd.read_parquet(cache / f'{year}.parquet', columns=['day', 'code', 'close'],
                                    filters=[('code', 'in', sorted(codes))])
            marks_by_day.update({day: group.set_index('code').close.to_dict() for day, group in frame.groupby('day')})
        movements = {}
        for row in result['distributions']:
            movements.setdefault(row['day'], []).append(row)
        trade_days = dict(tuple(trades.groupby('day')))
        record_days = {}
        ex_days = {}
        for event in sources:
            record_days.setdefault(event['record_day'], []).append(event)
            ex_days.setdefault(event['ex_day'], []).append(event)
        holding = {}
        marks = {}
        recorded = {(event['ex_day'], event['code']): 0 for event in sources if event['record_day'] < nav.day.iloc[0]}
        cash_rights = {}
        share_rights = {}
        cash = 100_000.
        for row in nav.itertuples(index=False):
            today = movements.get(row.day, [])
            expected_ex = {(event['ex_day'], event['code']) for event in ex_days.get(row.day, [])
                           if recorded[(event['ex_day'], event['code'])] > 0}
            expected_cash = {key for key, value in cash_rights.items()
                             if value > 0 and max(source_map[key]['cash_payment_day'], source_map[key]['ex_day']) < row.day}
            expected_shares = {key for key, quantity in share_rights.items() if quantity > 0
                               and source_map[key]['share_listing_day'] <= row.day}
            expected_shares.update(key for key in expected_ex
                                   if source_map[key]['capital_transfer_per_share'] > 0
                                   and source_map[key]['share_listing_day'] <= row.day)
            for kind, expected_keys in [('ex_rights', expected_ex), ('scheduled_gross_payment', expected_cash),
                                        ('scheduled_shares_listed', expected_shares)]:
                actual_keys = [(movement['ex_day'], movement['code']) for movement in today if movement['kind'] == kind]
                if set(actual_keys) != expected_keys or len(actual_keys) != len(expected_keys):
                    raise ValueError(f'missing/duplicate scheduled movement on {row.day}: {kind}')
            for movement in today:
                key = (movement['ex_day'], movement['code'])
                event = source_map[key]
                if movement['kind'] == 'ex_rights':
                    quantity = recorded[key]
                    if movement['day'] != event['ex_day'] or movement['recorded_shares'] != quantity:
                        raise ValueError('record-date inventory/timing mismatch')
                    nominal = Decimal(quantity) * Decimal(str(event['gross_cash_per_share']))
                    bonus = Decimal(quantity) * Decimal(str(event['capital_transfer_per_share']))
                    allocated = allocated_shares(bonus, movement, result.get('fractional_allocation_scenario', 'reject'))
                    if float(nominal) != movement['gross_cash']:
                        raise ValueError('logged rights differ from nominal source terms')
                    cash_rights[key] = float(nominal)
                    share_rights[key] = allocated
                elif movement['kind'] == 'scheduled_gross_payment':
                    if movement['day'] <= max(event['cash_payment_day'], event['ex_day']) or cash_rights.pop(key) != movement['cash']:
                        raise ValueError('cash made available before conservative payment convention')
                    cash += movement['cash']
                elif movement['kind'] == 'scheduled_shares_listed':
                    if movement['day'] < event['share_listing_day'] or share_rights.pop(key) != movement['shares']:
                        raise ValueError('new shares made available before listing')
                    holding[event['code']] = holding.get(event['code'], 0) + movement['shares']
                else:
                    raise ValueError('unknown distribution movement')
            if row.day in trade_days:
                sellable = dict(holding)
                for trade in trade_days[row.day].itertuples(index=False):
                    if trade.signed_shares < 0:
                        if -trade.signed_shares > sellable.get(trade.code, 0):
                            raise ValueError('T+1 or listing inventory violation')
                        sellable[trade.code] += trade.signed_shares
                    cash -= trade.signed_shares * trade.price + trade.fee
                    if cash < -.005:
                        raise ValueError('order used unavailable cash')
                    holding[trade.code] = holding.get(trade.code, 0) + trade.signed_shares
                    if holding[trade.code] < 0:
                        raise ValueError('sold unavailable inventory')
            for event in record_days.get(row.day, []):
                recorded[(event['ex_day'], event['code'])] = holding.get(event['code'], 0)
            marks.update(marks_by_day.get(row.day, {}))
            equity = cash + sum(quantity * marks[code] for code, quantity in holding.items() if quantity)
            equity += sum(cash_rights.values()) + sum(quantity * marks[code] for (_, code), quantity in share_rights.items() if quantity)
            if abs(cash - row.cash) > .005 or abs(equity - row.equity) > .005:
                raise ValueError(f'cash/equity reconciliation failed on {row.day}')
        reports.append(dict(scenario=stem, sessions=len(nav), terminal_equity=equity, terminal_cash=cash,
                            record_date_and_daily_cash_equity_reconciled=True,
                            t_plus_one_listing_and_movement_completeness_checked=True,
                            minute_drawdown_verified=False, dividend_taxes_settled=False))
    (args.result_dir / 'distribution_account_audit.json').write_text(json.dumps(reports, indent=2), encoding='utf-8')
    print(json.dumps(reports, indent=2))


if __name__ == '__main__':
    main()
