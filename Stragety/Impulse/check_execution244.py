# -*- coding: utf-8 -*-
# 离线审计 python Stragety/Impulse/check_execution244.py。先跑V244，详见V244.md。
# 核对全部订单的取价、申报容量、成交时点、费用、每日库存、分年权益与两池首次分化，不发送请求。
from itertools import product

import pandas as pd

from block_reset_core import CAPITAL
from capital_core import BASE
from execution_review_core import OUT, compare, get, verify
from selection_core import assemble_pool, market_cache
from supplement_report_core import equal


def first_diff(a, b):
    for day in a.index:
        if abs(a.at[day, "nav"]-b.at[day, "nav"]) > 1e-6:
            return day
    return ""


def check():
    summary = get(OUT, "risk")
    audit = OUT / "check"
    audit.mkdir(exist_ok=True)
    members = pd.read_csv(BASE / "members.csv", dtype=str)
    full = sorted(set(members.turn7.dropna()) | set(members.original.dropna()))
    assert len(full) == 144
    cache, days = market_cache(full, audit)
    m = assemble_pool("union", full, cache, days)
    paths = {}
    years = []
    gaps = []
    for r in summary.itertuples():
        daily, trades, orders = verify(m, r)
        paths[r.pool, r.rule, r.age, r.rest] = daily
        opening = CAPITAL
        for year, part in daily.groupby(daily.index.str[:4]):
            gain = part.nav.iloc[-1]/opening-1
            years.append(dict(pool=r.pool, rule=r.rule, age=r.age, rest=r.rest, year=year,
                              opening=opening, nav=part.nav.iloc[-1], gain=gain,
                              missing=part.missing.sum(), stranded=part.stranded.sum(), blocked=part.blocked.sum()))
            opening = part.nav.iloc[-1]
        equal(opening, r.cash)
        for row in daily[(daily.missing > 0) | daily.blocked].itertuples():
            where = trades[trades.date == row.Index]
            gaps.append(dict(pool=r.pool, rule=r.rule, age=r.age, rest=r.rest, day=row.Index,
                             missing=row.missing, stranded=row.stranded, blocked=row.blocked,
                             bought=" ".join(sorted(set(where.loc[where.qty > 0, "code"]))),
                             sold=" ".join(sorted(set(where.loc[where.qty < 0, "code"])))))
    result = compare(summary)
    # Use identical flat dates for both sides, even if the two exits are days apart.
    flat = pd.DataFrame({k: (v.targets.eq(0) & v.stranded.eq(0) & v.due.eq(0) & v.cash.eq(v.nav))
                         for k, v in paths.items()}).all(axis=1)
    ends = flat[flat & ~flat.shift(fill_value=True)].index
    assert len(ends) and flat.iloc[0] and flat.iloc[-1]
    points = []
    for item in result.itertuples():
        left = paths["original", item.rule, item.age, item.rest]
        right = paths["turn7", item.rule, item.age, item.rest]
        prior = 0.
        for day in ends:
            gap = left.at[day, "cash"]-right.at[day, "cash"]
            points.append(dict(rule=item.rule, age=item.age, rest=item.rest, day=day, original=left.at[day, "cash"],
                               turn7=right.at[day, "cash"], gap=gap, change=gap-prior))
            prior = gap
        equal(prior, item.delta)
    pd.DataFrame(points).to_csv(OUT / "settlements.csv", index=False)
    events = []
    for pool, rule, age, rest in product(("turn7", "original"), ("strict", "sell"), (2, 3), (10, 0)):
        current = paths[pool, rule, age, rest]
        original = paths[pool, rule, 2, 10]
        paired = paths["turn7", rule, age, rest] if pool == "original" else None
        start = first_diff(original, current)
        diff = current.cash.iloc[-1]-original.cash.iloc[-1]
        events.append(dict(pool=pool, rule=rule, age=age, rest=rest, first_nav_change=start, change=diff,
                           first_pool_change=first_diff(current, paired) if paired is not None else ""))
    for key, frame in (("pairs", result), ("years", years), ("gaps", gaps), ("first", events)):
        pd.DataFrame(frame).to_csv(OUT / (key+".csv"), index=False)
    print(result.round(6).to_string(index=False))
    print("Orders", summary.orders.sum(), "fills", summary.fills.sum(), "annual rows", len(years))
    print("Late fills", summary.late.sum(), "missing stock-days", summary.missing.sum())


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    check()
