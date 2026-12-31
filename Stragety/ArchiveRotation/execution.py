"""Shared offline execution and evaluation for archive rotation strategies."""

import argparse
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR, validate_days, validate_years
from Stragety.ArchiveRotation.distribution_book import DistributionBook


@dataclass(frozen=True)
class Rule:
    name: str
    style: str
    positions: int
    interval: int
    minimum_breadth: float
    daily_gate: bool = False
    retention_rank: int = 0
    replenish: bool = False
    trim_excess_fraction: float | None = None


@dataclass(frozen=True)
class ExitPlan:
    due: pd.DataFrame
    maximum_sessions: int
    cooldown_sessions: int = 0


EXECUTION_FIELDS = (
    'open_932', 'open_933', 'high_931', 'low_932', 'volume_931', 'volume_932', 'volume_933',
)


def load_panel(cache, years, supplement=None, fields=None):
    years = tuple(years)
    validate_years(years)
    if fields is None:
        fields = ['day', 'code', 'open', 'close', 'high', 'low', 'turnover_proxy', *EXECUTION_FIELDS]
    frames = []
    for year in years:
        source = supplement if (supplement and (supplement / f'{year}.json').exists()) else cache
        frames.append(pd.read_parquet(source / f'{year}.parquet', columns=fields))
    panel = pd.concat(frames, ignore_index=True)
    validate_days(panel.day)
    return panel


def market_fee(notional, sell, day):
    stamp = 0.0005 if day >= 20230828 else 0.001
    transfer = 0.00001 if day >= 20220429 else 0.00002
    return max(5.0, notional * 0.00025) + notional * (transfer + (stamp if sell else 0))


def legal_prices(previous, fraction):
    price = Decimal(str(previous))
    band = Decimal(str(fraction))
    upper = float((price * (1 + band)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))
    lower = float((price * (1 - band)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))
    return upper, lower


def execution_quote(bar, previous, sell, slip_bp, strict_limits, day=None, minute=None):
    # Status ST, IPO and ex-rights references need external point-in-time
    # data. The 5% stress case refuses to rely on a 10% price band.
    code = getattr(bar, 'code', '')
    growth_limit = code.startswith('sh688') or (
        code.startswith(('sz300', 'sz301')) and day is not None and day >= 20200824)
    fraction = 0.20 if growth_limit else 0.10
    if strict_limits or (getattr(bar, 'risk_warning', 0) == 1 and not growth_limit):
        fraction = 0.05
    if not math.isfinite(previous) or previous <= 0:
        return None
    upper, lower = legal_prices(previous, fraction)
    # Separate minute stamps keep stock-sale proceeds available before buys.
    minute = (932 if sell else 933) if minute is None else minute
    prior = minute - 1
    observed_volume = getattr(bar, f'volume_{prior}')
    fill_volume = getattr(bar, f'volume_{minute}', observed_volume)
    price = getattr(bar, f'open_{minute}')
    if not observed_volume or not fill_volume or not lower < price < upper:
        return None
    if sell and getattr(bar, f'high_{prior}') <= lower:
        return None
    if not sell and getattr(bar, f'low_{prior}') >= upper:
        return None
    adjusted = round(price * (1 - slip_bp / 10_000 if sell else 1 + slip_bp / 10_000), 2)
    if lower < adjusted < upper:
        # Previous volume sets the order size. Realized bar volume limits
        # the fill afterward, including a zero-volume bar that cannot fill.
        return adjusted, int(min(observed_volume, fill_volume) * 100 * 0.02)
    return None


def order_quantity(code, maximum, sell, held=0):
    if sell and 0 < held <= maximum:
        return held
    if code.startswith('sh688'):
        if sell and 0 < held < 200:
            return held if maximum >= held else 0
        return maximum if maximum >= 200 else 0
    return maximum // 100 * 100


def replay(panel, scores, breadth, start, end, rule, cash, slip_bp, strict_limits,
           known_suspensions=None, exit_plan=None, distribution_events=None, execution_schedule=None,
           target_exposure=None, fractional_allocation='reject', new_entry_allowed=None):
    validate_days((start, end, panel.day.min(), scores.index.min(), breadth.index.min()))
    if new_entry_allowed is not None:
        validate_days(new_entry_allowed.index)
        if (not new_entry_allowed.index.equals(scores.index) or not new_entry_allowed.columns.equals(scores.columns)
                or not new_entry_allowed.dtypes.eq(bool).all()
                or not new_entry_allowed.isin([True, False]).to_numpy().all()):
            raise ValueError('new-entry mask must align with scores and contain only booleans')
    if target_exposure is not None:
        validate_days(target_exposure.index)
        if (not target_exposure.index.equals(scores.index) or not target_exposure.between(0, 1).all()
                or not rule.replenish or rule.trim_excess_fraction is None):
            raise ValueError('target exposure requires aligned fractions in [0,1] and refill/trim orders')
    if execution_schedule is not None:
        minutes = [minute for minute, _ in execution_schedule]
        sides = [sell for _, sell in execution_schedule]
        if (not minutes or minutes != sorted(set(minutes)) or any(minute not in range(932, 941) for minute in minutes)
                or sides != sorted(sides, reverse=True)):
            raise ValueError('execution phases must advance within 09:32-09:40, with sells before buys')
    opening_cash = cash
    holding = {}
    opened = {}
    pending_exits = set()
    reentry_after = {}
    marks = {}
    stale = {}
    held_anomalies = set()
    missing_writeoffs = []
    suspended_stock_days = 0
    chosen = []
    fills = []
    equity = []
    dates = scores.index
    last_signal_day = -rule.interval
    active = panel.loc[panel.day.between(start, end)]
    book = DistributionBook(distribution_events, int(active.day.min()), fractional_allocation) if distribution_events is not None else None

    for day, today in active.groupby('day', sort=True):
        session = dates.get_loc(day)
        if session == 0:
            if book is not None:
                book.record_close(day, holding, opened)
            continue
        prior = dates[session - 1]
        if book is not None:
            for bar in today.loc[today.code.isin(holding)].itertuples(index=False):
                if (not hasattr(bar, 'execution_preclose') or not math.isfinite(bar.execution_preclose)
                        or bar.execution_preclose <= 0):
                    raise ValueError(f'missing distribution execution reference: {day} {bar.code}')
                if round(abs(marks[bar.code] - bar.execution_preclose), 4) >= .009 and (day, bar.code) not in book.keys:
                    raise ValueError(f'uncovered held reference change: {day} {bar.code} {marks[bar.code]} -> {bar.execution_preclose}')
            cash += book.open_session(day, holding, marks, opened)
        capital = cash + sum(quantity * marks[code] for code, quantity in holding.items())
        if book is not None:
            capital += book.asset_value(marks)
        exposure = 1. if target_exposure is None else float(target_exposure.at[prior])
        target = capital * exposure / rule.positions
        strength = breadth.at[prior]
        risk_allowed = math.isfinite(strength) and strength >= rule.minimum_breadth
        if exit_plan is not None:
            for code in holding:
                expired = session - opened[code] >= exit_plan.maximum_sessions
                triggered = code in exit_plan.due.columns and exit_plan.due.at[prior, code] == 1
                if expired or triggered or (rule.daily_gate and not risk_allowed):
                    pending_exits.add(code)
        if rule.daily_gate and not risk_allowed:
            chosen = []
            last_signal_day = session - rule.interval
        elif session - last_signal_day >= rule.interval:
            last_signal_day = session
            if risk_allowed:
                ranks = scores.loc[prior].dropna().sort_index().sort_values(ascending=False, kind='stable')
                if exit_plan is not None:
                    ranks = ranks.drop(index=list(holding), errors='ignore')
                    ranks = ranks.drop(index=[code for code, ready in reentry_after.items()
                                              if session < ready], errors='ignore')
                retained = []
                if exit_plan is not None:
                    retained = [code for code in holding if code not in pending_exits]
                elif rule.retention_rank:
                    allowed = set(ranks.head(rule.retention_rank).index)
                    retained = [code for code in holding if code in allowed]
                new_ranks = ranks.drop(index=retained, errors='ignore')
                if new_entry_allowed is not None:
                    new_ranks = new_ranks.loc[new_entry_allowed.loc[prior, new_ranks.index]]
                new_entries = new_ranks.head(
                    max(0, rule.positions - len(retained))).index.tolist()
                chosen = retained + new_entries
            else:
                chosen = []
        if exit_plan is not None:
            chosen = [code for code in chosen if code not in pending_exits]
        relevant = set(chosen).union(holding)
        if book is not None:
            relevant.update(book.pending_codes)
        rows = {bar.code: bar for bar in today.loc[today.code.isin(relevant)].itertuples(index=False)}

        # Orders are formed on the prior close. Only opening execution and
        # capacity refer to the current session. Sells come before new buys.
        sells = set(pending_exits if exit_plan is not None else holding.keys() - set(chosen))
        trim_quantities = {}
        if rule.trim_excess_fraction is not None:
            for code in holding.keys() & set(chosen):
                total_shares = holding[code] + (book.pending_shares(code) if book is not None else 0)
                if marks[code] > 0 and total_shares * marks[code] > target * (1 + rule.trim_excess_fraction):
                    trim_quantities[code] = min(holding[code], max(0, total_shares - int(target / marks[code])))
                    sells.add(code)
        sold_today = set()
        buy_codes = [code for code in chosen if code not in pending_exits
                     and (rule.replenish or code not in holding)]
        phases = execution_schedule if execution_schedule is not None else ((932, True), (933, False))
        for minute, sell in phases:
            codes = sorted(sells) if sell else buy_codes
            for code in codes:
                if sell and code not in holding:
                    continue
                if (not sell and code not in holding and new_entry_allowed is not None
                        and not new_entry_allowed.at[prior, code]):
                    continue
                occupied = set(holding) | (book.pending_codes if book is not None else set())
                if not sell and code not in occupied and len(occupied) >= rule.positions:
                    continue
                if not sell and session < reentry_after.get(code, 0):
                    continue
                if not sell and rule.trim_excess_fraction is not None and code in sold_today:
                    continue
                bar = rows.get(code)
                if bar is None:
                    continue
                if hasattr(bar, 'execution_preclose'):
                    if bar.trading != 1 or (not sell and bar.risk_warning != 0):
                        continue
                    previous = bar.execution_preclose
                else:
                    previous = bar.previous_close if sell else bar.prior_market_close
                quote = execution_quote(bar, previous, sell, slip_bp, strict_limits, day, minute)
                if quote is None:
                    continue
                price, capacity = quote
                if sell:
                    desired = trim_quantities.get(code, holding[code])
                    quantity = order_quantity(code, min(desired, capacity), True, holding[code])
                else:
                    current_value = holding.get(code, 0) * price
                    if book is not None:
                        current_value += book.pending_shares(code) * price
                    amount = min(cash, max(0., target - current_value))
                    maximum = min(int(max(0.0, amount - 5) / (price * 1.001)), capacity)
                    quantity = order_quantity(code, maximum, False)
                if quantity <= 0:
                    continue
                notional = quantity * price
                fee = market_fee(notional, sell, day)
                if sell:
                    sold_today.add(code)
                    cash += notional - fee
                    holding[code] -= quantity
                    if code in trim_quantities:
                        trim_quantities[code] -= quantity
                    if not holding[code]:
                        del holding[code]
                        opened.pop(code, None)
                        pending_exits.discard(code)
                        if exit_plan is not None and exit_plan.cooldown_sessions:
                            reentry_after[code] = session + exit_plan.cooldown_sessions + 1
                else:
                    if notional + fee > cash:
                        continue
                    cash -= notional + fee
                    holding[code] = holding.get(code, 0) + quantity
                    if exit_plan is not None and code not in opened:
                        opened[code] = session
                fill = (int(day), code, -quantity if sell else quantity, price, fee)
                fills.append(fill + (minute,) if execution_schedule is not None else fill)

        for code in list(holding):
            bar = rows.get(code)
            if bar is None:
                if known_suspensions is not None and (day, code) in known_suspensions:
                    stale[code] = 0
                    suspended_stock_days += 1
                    continue
                stale[code] = stale.get(code, 0) + 1
                if stale[code] == 20:
                    missing_writeoffs.append((int(day), code, holding[code]))
                    del holding[code]
                    marks.pop(code, None)
                    opened.pop(code, None)
                    pending_exits.discard(code)
                continue
            stale[code] = 0
            if bar.previous_close > 0 and abs(bar.open / bar.previous_close - 1) > 0.111:
                held_anomalies.add((int(day), code))
            marks[code] = bar.close
        assets = 0.
        if book is not None:
            for code in book.pending_codes - holding.keys():
                if code in rows:
                    marks[code] = rows[code].close
            assets = book.asset_value(marks)
            book.record_close(day, holding, opened)
        equity.append((int(day), cash + sum(quantity * marks[code] for code, quantity in holding.items()) + assets, cash))

    nav = pd.DataFrame(equity, columns=['day', 'equity', 'cash'])
    if nav.empty:
        raise ValueError('no replay sessions in the requested interval')
    line = np.r_[opening_cash, nav.equity.to_numpy()]
    days = (pd.Timestamp(str(nav.day.iloc[-1])) - pd.Timestamp(str(nav.day.iloc[0]))).days + 1
    result = dict(rule=rule.name, start=int(nav.day.iloc[0]), end=int(nav.day.iloc[-1]),
                  annualized=float((line[-1] / line[0]) ** (365.2425 / days) - 1),
                  net_return=float(line[-1] / line[0] - 1),
                  max_drawdown=float((1 - line / np.maximum.accumulate(line)).max()),
                  transactions=len(fills), exposure=float((1 - nav.cash / nav.equity).mean()),
                  held_price_jump_keys=sorted(held_anomalies), missing_writeoffs=missing_writeoffs,
                  suspended_stock_days=suspended_stock_days,
                  one_way_slippage_bp=slip_bp, strict_limits=strict_limits)
    if book is not None:
        result.update(return_basis='fees_paid_gross_distributions_tax_unsettled', taxes_settled=False,
                      distributions=book.entries, terminal_receivable_assets=book.asset_value(marks))
        if fractional_allocation != 'reject':
            result['fractional_allocation_scenario'] = fractional_allocation
            result['actual_fractional_allocation_verified'] = False
    if new_entry_allowed is not None:
        result['new_entries_filtered_by_prior_signal'] = True
    columns = ['day', 'code', 'signed_shares', 'price', 'fee']
    if execution_schedule is not None:
        columns.append('minute')
        result['execution_schedule'] = execution_schedule
    orders = pd.DataFrame(fills, columns=columns)
    return result, nav, orders


def run_cli(rules, make_features, description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--capital', type=float, default=100_000)
    parser.add_argument('--stage', choices=('development', 'holdout'), default='development')
    parser.add_argument('--rule', choices=tuple(rule.name for rule in rules))
    args = parser.parse_args()
    if args.stage == 'holdout' and args.rule is None:
        parser.error('holdout evaluation requires a single locked rule')
    if not math.isfinite(args.capital) or args.capital <= 0:
        parser.error('capital must be positive and finite')

    years = range(MIN_YEAR, 2024 if args.stage == 'development' else 2026)
    panel = load_panel(args.cache, years)
    close = panel.pivot(index='day', columns='code', values='close')
    turnover = panel.pivot(index='day', columns='code', values='turnover_proxy')
    high = panel.pivot(index='day', columns='code', values='high')
    low = panel.pivot(index='day', columns='code', values='low')
    scores, breadth = make_features(close, turnover, high, low)
    previous = close.shift(1).stack().rename('prior_market_close')
    panel = panel.join(previous, on=['day', 'code'])
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    if args.stage == 'development':
        splits = {'train': (20200101, 20221231), 'validation': (20230101, 20231231)}
    else:
        splits = {'holdout': (20240101, 20251231)}
    selected = [rule for rule in rules if args.rule is None or args.rule == rule.name]
    run_splits(panel, scores, breadth, selected, splits, args.capital, args.output, args.stage)


def run_splits(panel, scores, breadth, rules, splits, capital, output, stage,
               known_suspensions=None, exit_plans=None, distribution_events=None, execution_schedules=None,
               target_exposure=None, fractional_allocation='reject', new_entry_masks=None):
    output.mkdir(parents=True, exist_ok=True)
    results = []
    for rule in rules:
        for name, (start, end) in splits.items():
            for label, slippage, strict in [('standard', 10, False), ('stress', 25, True)]:
                stem = f'{name}_{rule.name}_{label}'
                try:
                    result, nav, orders = replay(panel, scores[rule.style], breadth, start, end, rule,
                                                 capital, slippage, strict, known_suspensions,
                                                 exit_plans.get(rule.name) if exit_plans else None, distribution_events,
                                                 execution_schedules.get(rule.name) if execution_schedules else None,
                                                 target_exposure, fractional_allocation,
                                                 new_entry_masks.get(rule.name) if new_entry_masks else None)
                except ValueError as error:
                    if distribution_events is not None:
                        (output / f'{stem}_failure.json').write_text(json.dumps(dict(
                            status='incomplete', start=start, end=end, rule=rule.name,
                            reason=str(error), taxes_settled=False), indent=2), encoding='utf-8')
                    raise
                result['split'] = name
                results.append(result)
                nav.to_csv(output / f'{stem}_equity.csv', index=False)
                orders.to_csv(output / f'{stem}_orders.csv', index=False)
                basis = 'GROSS/tax-unsettled ' if distribution_events is not None else ''
                print(stem, f"{basis}CAGR={result['annualized']:.2%}",
                      f"MDD={result['max_drawdown']:.2%}", flush=True)
    (output / f'{stage}.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
