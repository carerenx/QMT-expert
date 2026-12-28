# -*- coding: utf-8 -*-
# 离线核对 python Stragety/Impulse/check_budget250.py。先完成V250，见V250.md。
# 按原限价、分钟量、已达明细和终态还原每根能否再次申报，检查没有输出委托的分钟。
from collections import defaultdict
from math import floor, fsum

import pandas as pd

from capital_core import BASE
from execution_review_core import folder, get
from main_data import ROOT
from selection_core import assemble_pool, market_cache
from supplement_report_core import equal

OUT = ROOT/"v250"
KEYS = ["pool", "rule", "age", "rest"]


def affordable(cash, price):
    return max(0, int(min((cash-5)/1.00152, cash/1.00182)/price/100)*100)


def traces(m, row, day_orders, fills):
    """Use only information available by minute t to decide whether another order was possible."""
    i = m.days.get_loc(row.day)
    j = m.codes.index(row.code)
    own = {o.minute: o for o in day_orders if o.code == row.code}
    assert len(own) == row.orders
    spent = 0.
    bought = 0
    peak = 0
    exhausted = False
    for t in range(int(row.time), int(row.time)+20):
        pending = []
        for order in day_orders:
            if order.minute >= t:
                continue
            details = fills[order.minute, order.code]
            arrived = sum(f.qty for f in details if f.detail <= t)
            # In the simulation, unfilled orders are canceled at start+11, possibly before final detail.
            if arrived < order.submit:
                if t < order.minute+11 or arrived != order.qty:
                    pending.append(order.code)
        for f in [x for o in day_orders if o.code == row.code and o.minute < t
                  for x in fills[o.minute, row.code] if x.detail == t]:
            bought += f.qty
            spent += f.price*f.qty+f.fee
        bar = m.bars[i, t-row.age, j]
        price = floor(min(1.095*m.reference[i, j], 1.01*bar[3])*100+1e-8)/100
        budget = row.budget-spent
        ready = affordable(budget, price)
        cap = int(.01*bar[4])//100*100
        if t == row.time:
            assert not pending and ready == row.possible and cap == row.capacity
            equal(price, row.limit)
        if not pending and bar[4] and ready == 0:
            exhausted = True
        candidate = 0 if pending or exhausted else min(ready, cap)
        actual = own.pop(t, None)
        if actual:
            assert actual.submit == candidate, (row.day, row.code, t, candidate, actual)
            equal(actual.limit, price)
            peak = max(peak, bought+actual.submit)
        else:
            assert not candidate, (row.day, row.code, t, candidate)
        yield dict(day=row.day, code=row.code, minute=t, price=price, volume=bar[4], capacity=cap,
                   budget_left=budget, ready=ready, pending=" ".join(pending), exhausted=exhausted,
                   bought=bought, submit=candidate)
    assert not own and peak == row.peak
    legs = [f for (start, code), records in fills.items() if code == row.code for f in records]
    equal(row.remaining, row.budget-fsum(f.qty*f.price+f.fee for f in legs))
    assert row.bought == sum(f.qty for f in legs)


def check(m, item, group):
    src = folder(*item)
    orders = defaultdict(list)
    for o in get(src, "orders").itertuples():
        if o.side > 0:
            orders[o.date].append(o)
    fills = defaultdict(lambda: defaultdict(list))
    for f in get(src, "fills").itertuples():
        if f.qty > 0:
            fills[f.date][f.start, f.code].append(f)
    result = []
    n = 0
    for row in group.itertuples():
        for point in traces(m, row, orders[row.day], fills[row.day]):
            n += 1
            if row.budget_only or row.order_only:
                result.append(dict(**dict(zip(KEYS, item, strict=True)), **point))
    assert n == 20*len(group)
    return result


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    audit = OUT/"checks"
    audit.mkdir(exist_ok=True)
    data = get(OUT, "budget")
    members = pd.read_csv(BASE/"members.csv", dtype=str)
    codes = sorted(set(members.original.dropna()) | set(members.turn7.dropna()))
    cache, days = market_cache(codes, audit)
    market = assemble_pool("union", codes, cache, days)
    examples = []
    for key, records in data.groupby(KEYS):
        examples.extend(check(market, key, records))
    detail = pd.DataFrame(examples)
    detail.to_csv(OUT/"trace.csv", index=False)
    print("checked", 20*len(data), "stock-minutes,", data.orders.sum(), "buy orders")
    print(detail[(detail.minute.isin([41,43,52,54,60]))].round(2).to_string(index=False))
