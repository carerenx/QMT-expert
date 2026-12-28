"""Reconstruct settled buying budgets before each original batch. See V250.md."""
from collections import defaultdict
from math import floor, fsum, isfinite

from block_reset_core import CAPITAL
from buffered_core import allocate_budget
from execution_review_core import get, limit_at, verify
from journal_replay_core import quote
from lot_core import reserve
from order_guard import start
from recovery_core import add_budget
from supplement_report_core import equal


def lots(budget, price):
    """Upper bound at one limit, including one commission. No volume information."""
    if not isfinite(budget) or not isfinite(price) or budget < -1e-6 or price <= 0:
        raise ValueError("invalid budget or limit")
    n = max(0, floor(budget/(100*price)))
    while n:
        amount = n*100*price
        if amount*1.00152+max(5., amount*.0003) <= budget+1e-9:
            break
        n -= 1
    return n*100


def allocate(m, i, row, age, minute, opening, held, cash):
    """Only use the pinned prior quotes and the cash available before the buys."""
    picks = row.picks.split()
    assert len(set(picks)) == len(picks) == 5 and set(held) == set(picks).intersection(opening)
    quotes = {c: quote(m, i, minute, c, age=age) for c in picks}
    mark = {c: held.get(c, 0)*quotes[c]["close"] for c in picks}
    value = fsum(mark.values())
    if row.refill:
        assert row.exposure == 1 and row.left == 8 and row.mode == "dip"
        budgets = add_budget(cash, held, picks, quotes)
        gaps = {c: max((cash+value)/5-mark[c], 0.) for c in picks}
        size = fsum(gaps.values())
        expected = {c: gap*cash/size if size > cash else gap for c, gap in gaps.items()}
    else:
        state = start(row.Index, cash, held, picks, stress=True)
        state["opening"] = list(opening)
        state["quote_age"] = age
        budgets = allocate_budget(state, minute, m.codes, quotes, exposure=row.exposure, entry_cap=.25)["budget"]
        names = [m.codes.index(c) for c in picks if c not in held]
        spendable = max(0., row.exposure*(cash+value)-value)
        slot = spendable/len(names)
        amounts = reserve(names, slot, m.bars[i, minute-age], m.reference[i], True, .02)
        expected = {m.codes[j]: min(amounts[j], .25*(cash+value)) for j in names}
    assert set(expected) == set(budgets)
    for c, amount in budgets.items():
        equal(amount, expected[c])
    assert fsum(budgets.values()) <= cash+1e-6
    return budgets, quotes


def compare_orders(m, i, minute, age, code, budget, q, orders):
    assert q["minute"] == minute-age and q["code"] == code
    limit = limit_at(1, q["close"], q["reference"])
    possible = lots(budget, limit)
    capacity = int(.01*q["volume"])//100*100
    remaining = budget
    first = 0
    for order in orders:
        assert order.side == 1 and minute <= order.minute < minute+20
        stamp = quote(m, i, order.minute, code, age=age)
        current = limit_at(1, stamp["close"], stamp["reference"])
        equal(order.limit, current)
        maximum = int(.01*stamp["volume"])//100*100
        assert min(lots(remaining, current), maximum) == order.submit
        remaining -= order.qty*order.price+order.fee
        assert remaining >= -1e-6
        if order.minute == minute:
            first = order.submit
    assert first == min(possible, capacity)
    return dict(budget=budget, limit=limit, volume=q["volume"], capacity=capacity,
                possible=possible, first=first, remaining=remaining, time=minute, quote=minute-age,
                last_limit=orders[-1].limit if orders else None)


def audit(m, r, root):
    daily, trades, orders = verify(m, r)
    log = get(root, "minutes").set_index("day")
    by_day = defaultdict(list)
    for f in trades.itertuples():
        by_day[f.date].append(f)
    buys = defaultdict(list)
    for o in orders.loc[orders.side == 1].itertuples():
        buys[o.date, o.code].append(o)
    positions = {}
    receivables = defaultdict(float)
    cash = CAPITAL
    rows = []
    for row in log.itertuples():
        day = row.Index
        i = m.days.get_loc(day)
        for code, n in positions.items():
            j = m.codes.index(code)
            dividend = float(m.div[i, j])*n
            if dividend:
                receivables[i+5] += dividend
            positions[code] = floor(n*m.split[i, j]+1e-8)
        cash += receivables.pop(i, 0.)
        opening = positions.copy()
        minute = 60 if set(opening)-set(row.picks.split()) else 41
        fills = by_day.pop(day, [])
        for f in fills:
            if f.qty >= 0:
                continue
            if row.pinned:
                assert f.detail <= minute
            cash -= f.qty*f.price+f.fee
            positions[f.code] += f.qty
            if not positions[f.code]:
                del positions[f.code]
        if row.pinned:
            budgets, quotes = allocate(m, i, row, r.age, minute, opening, positions, cash)
            for c, value in budgets.items():
                plan = compare_orders(m, i, minute, r.age, c, value, quotes[c], buys.pop((day, c), []))
                rows.append(dict(day=day, code=c, available=cash, exposure=row.exposure, **plan))
        for f in fills:
            if f.qty <= 0:
                continue
            assert row.pinned and f.start >= minute
            cash -= f.qty*f.price+f.fee
            positions[f.code] = positions.get(f.code, 0)+f.qty
        equal(cash, daily.at[day, "cash"])
        equal(fsum(receivables.values()), daily.at[day, "due"])
    assert not by_day and not buys and not positions and not receivables
    return rows
