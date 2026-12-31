"""Fixed-budget event labels with cash, partial fills and marked unsold shares.

Unknown corporate/reference changes and active minute gaps stay unresolved.
Explicit original-verified cash-only inputs may use scheduled gross rights
without reinvestment. No actual broker receipt or dividend-tax claim.
"""

from collections import Counter
from functools import lru_cache
import math

import numpy as np

from Stragety.ArchiveRotation.date_scope import validate_days
from Stragety.ArchiveRotation.distribution_book import DistributionBook
from Stragety.ArchiveRotation.execution import execution_quote, market_fee, order_quantity


def event_return(entry, exit_bar, terminal_mark, entry_day, exit_day, budget, slippage=10):
    """None bars mean VERIFIED untradeable sessions, never unknown missing data."""
    validate_days([entry_day, exit_day])
    if exit_day <= entry_day:
        raise ValueError('event exit must follow entry for T+1')
    if entry is None or entry.trading != 1 or entry.risk_warning != 0:
        return 0., 0, 0
    quote = execution_quote(entry, entry.execution_preclose, False, slippage, False, entry_day)
    if quote is None:
        return 0., 0, 0
    price, capacity = quote
    # Use the replay's sizing reserve as well as its actual charged fees.
    maximum = min(int(max(0., budget - 5) / (price * 1.001)), capacity)
    quantity = order_quantity(entry.code, maximum, False)
    if not quantity:
        return 0., 0, 0
    cash = budget - quantity * price - market_fee(quantity * price, False, entry_day)
    sold = 0
    quote = (execution_quote(exit_bar, exit_bar.execution_preclose, True, slippage, False, exit_day)
             if exit_bar is not None and exit_bar.trading == 1 else None)
    if quote is not None:
        price, capacity = quote
        sold = order_quantity(entry.code, min(quantity, capacity), True, quantity)
        if sold:
            cash += sold * price - market_fee(sold * price, True, exit_day)
    remaining = quantity - sold
    if remaining and not math.isfinite(terminal_mark):
        return np.nan, quantity, sold
    value = cash + remaining * terminal_mark if remaining else cash
    return value / budget - 1, quantity, sold


def scheduled_cash_rights(events, days, code, bought, sold):
    """Value cash-only rights for one buy and one terminal sale; no reinvestment."""
    if any(event.capital_transfer_per_share != 0 for event in events):
        raise ValueError('event cash-rights labels do not support stock distributions')
    book = DistributionBook(events, int(days[0]))
    inventory = {}
    marks = {}
    credit = 0.
    for index, day in enumerate(days):
        credit += book.open_session(int(day), inventory, marks)
        if index == 0:
            inventory[code] = bought
        if index == len(days) - 1:
            inventory[code] -= sold
        book.record_close(int(day), inventory)
    return credit + book.asset_value(marks), book.entries


def marked_labels(panel, reference, selected, *, holding=20, budget=100_000 / 12, cash_distributions=None):
    """Label all mature selected decisions; leave truly unknown outcomes as NaN."""
    validate_days(panel.day)
    validate_days(reference.day)
    validate_days(selected.index)
    days = selected.index.to_numpy()
    codes = selected.columns.to_numpy()
    shape = selected.shape
    labels = np.full(shape, np.nan, dtype=np.float32)
    close = panel.pivot(index='day', columns='code', values='close').reindex(index=days, columns=codes)
    available = close.notna().to_numpy()
    marks = close.ffill().to_numpy()
    wide = {key: reference.pivot(index='day', columns='code', values=key).reindex(index=days, columns=codes)
            for key in ('trading', 'risk_warning', 'daily_ref_close', 'execution_preclose')}
    trading = wide['trading'].to_numpy()
    unknown = (~wide['trading'].isin([0, 1]).to_numpy()
               | ((trading == 1) & (~available | wide['risk_warning'].isna().to_numpy()
                                     | ~wide['execution_preclose'].gt(0).to_numpy()))
               | ((trading == 0) & available))
    previous = wide['daily_ref_close'].shift()
    changed = ((previous - wide['execution_preclose']).abs().ge(.009)
               & previous.gt(0) & wide['execution_preclose'].gt(0))
    changed |= wide['trading'].eq(0) & (wide['daily_ref_close'] - previous).abs().ge(.009)
    cash_by_code = {}
    if cash_distributions is not None:
        keys = set()
        for event in cash_distributions:
            if event.capital_transfer_per_share != 0:
                raise ValueError('event cash-rights labels do not support stock distributions')
            key = (event.ex_day, event.code)
            if key in keys:
                raise ValueError('ambiguous event cash distribution')
            keys.add(key)
            cash_by_code.setdefault(event.code, []).append(event)
            if event.ex_day in changed.index and event.code in changed.columns:
                observed = wide['execution_preclose'].at[event.ex_day, event.code]
                if not math.isfinite(observed) or abs(observed - event.ex_reference) > .011:
                    raise ValueError('cash source and event reference differ')
                changed.at[event.ex_day, event.code] = False
    unknown_prefix = np.vstack([np.zeros((1, shape[1]), dtype=np.int32),
                                unknown.cumsum(axis=0, dtype=np.int32)])
    changed_prefix = np.vstack([np.zeros((1, shape[1]), dtype=np.int32),
                                changed.to_numpy().cumsum(axis=0, dtype=np.int32)])
    groups = panel.groupby('day', sort=False).indices

    @lru_cache(maxsize=2 * (holding + 2))
    def bars(index):
        indices = groups.get(days[index], [])
        return {row.code: row for row in panel.iloc[indices].itertuples(index=False)}

    counts = Counter()
    cash_labels = []
    selection = selected.to_numpy(dtype=bool)
    for signal in range(max(0, len(days) - holding - 1)):
        entry_index = signal + 1
        exit_index = entry_index + holding
        entry_bars = bars(entry_index)
        exit_bars = bars(exit_index)
        for column in np.flatnonzero(selection[signal]):
            counts['mature_decisions'] += 1
            if unknown[entry_index, column]:
                counts['unresolved_entry'] += 1
                continue
            code = codes[column]
            result, bought, sold = event_return(
                entry_bars.get(code), exit_bars.get(code), marks[exit_index, column],
                int(days[entry_index]), int(days[exit_index]), budget)
            if not bought:
                labels[signal, column] = 0
                counts['known_no_entry'] += 1
                continue
            # An ex-event on the entry morning confers no rights to this new buy.
            if changed_prefix[exit_index + 1, column] != changed_prefix[entry_index + 1, column]:
                counts['unresolved_reference_change'] += 1
                continue
            if unknown_prefix[exit_index + 1, column] != unknown_prefix[entry_index, column]:
                counts['unresolved_held_minutes'] += 1
                continue
            if not math.isfinite(result):
                counts['unresolved_terminal_mark'] += 1
                continue
            rights = [event for event in cash_by_code.get(code, [])
                      if days[entry_index] < event.ex_day <= days[exit_index]]
            if rights:
                value, entries = scheduled_cash_rights(rights, days[entry_index:exit_index + 1], code, bought, sold)
                result += value / budget
                if value:
                    cash_labels.append(dict(decision_day=int(days[signal]), code=str(code),
                                            entry_shares=int(bought), terminal_sold_shares=int(sold),
                                            gross_cash_asset=value, movements=entries,
                                            broker_receipt_verified=False, taxes_settled=False))
            labels[signal, column] = result
            counts['full_exit' if sold == bought else 'partial_exit' if sold else 'no_exit_marked'] += 1
        if signal % 100 == 0:
            print('label cursor', days[signal], 'mature decisions', counts['mature_decisions'], flush=True)
    counts['finite_labels'] = int(np.isfinite(labels).sum())
    resolved = sum(counts[key] for key in ('known_no_entry', 'full_exit', 'partial_exit', 'no_exit_marked'))
    unresolved = sum(counts[key] for key in ('unresolved_entry', 'unresolved_reference_change',
                                            'unresolved_held_minutes', 'unresolved_terminal_mark'))
    if resolved != counts['finite_labels'] or resolved + unresolved != counts['mature_decisions']:
        raise ValueError('event-label outcomes do not conserve selected decisions')
    counts['budget_yuan'] = budget
    if cash_distributions is not None:
        counts['cash_rights_labels'] = cash_labels
    return labels, dict(counts)
