# -*- coding: utf-8 -*-
# 离线检查 python Stragety/Impulse/check_lot248.py。先完成V248，见V248.md。
# 逐笔从已成交股数重算下一笔的可成交上限，核原始限价与参与量，滚动核账，拆分当段与后续差额。
from collections import defaultdict
from types import SimpleNamespace

import pandas as pd

from block_names_core import account
from block_reset_core import CUTOFF, settled
from buy_cap_core import CLEAR, CODE, FIRST, MODES
from capital_core import BASE
from execution_review_core import check_order, get, limit_at
from main_data import ROOT
from selection_core import assemble_pool, market_cache
from supplement_report_core import equal

OUT = ROOT / "v248"
KEYS = ["rule", "age", "rest", "provider"]


def audit_orders(m, row, orders, fills):
    legs = defaultdict(list)
    for f in fills.itertuples():
        legs[f.date, f.code, f.start].append(f)
    active_day = "2026-06-10" if row.rest == 0 else "2026-06-09"
    maximum = 200 if row.rest == 0 else 100
    consumed = 0
    last = None
    for order in orders.itertuples():
        key = (order.date, order.code, order.minute)
        details = legs.pop(key, [])
        limited = ((row.mode == "day" and order.date == active_day) or
                   (row.mode == "episode" and FIRST <= order.date < "2026-06-26"))
        if not (limited and order.code == CODE and order.side == 1):
            check_order(order, details, m, row.age, row.rest, row.rule)
            continue
        assert last is None or last < (order.date, order.minute)
        last = (order.date, order.minute+row.rest)
        i = m.days.get_loc(order.date)
        j = m.codes.index(CODE)
        q = m.bars[i, order.minute-row.age, j]
        assert 40 <= order.minute < 100 and 0 < order.submit <= int(q[4]*.01) and order.submit % 100 == 0
        equal(order.limit, limit_at(1, q[3], m.reference[i,j]))
        allowed = min(maximum-consumed, order.submit)
        if allowed:
            check_order(order._replace(submit=allowed), details, m, row.age, row.rest, row.rule)
        else:
            assert not details and order.qty == order.price == order.fee == 0
        consumed += sum(f.qty for f in details)
        assert 0 <= consumed <= maximum
    assert not legs and consumed == row.used


def audit_case(m, r):
    dest = OUT/"turn7"/r.rule/f"age{r.age}_rest{r.rest}"/r.provider/r.mode
    orders = get(dest, "orders")
    fills = get(dest, "fills")
    daily = get(dest, "daily").set_index("day")
    log = get(dest, "minutes")
    assert len(daily) == 35 and daily.index.is_unique and daily.index.is_monotonic_increasing
    assert settled(daily.loc[CLEAR]) and settled(daily.loc[CUTOFF])
    assert len(orders) == r.orders == log.orders.sum() and len(fills) == r.fills == log.fills.sum()
    assert not orders.duplicated(["code", "date", "minute"]).any()
    equal(orders.fee.sum(), r.fees)
    equal(daily.at[CLEAR, "cash"], r.clear)
    equal(daily.at[CUTOFF, "cash"], r.cash)
    meta = SimpleNamespace(first=FIRST, end=CUTOFF, days=len(daily), fills=r.fills, cost=r.fees, pnl=r.cash-r.opening)
    records = account(m, dest, meta, m.days.strftime("%Y-%m-%d").tolist(), capital=r.opening)
    total = fills.loc[fills.code == CODE]
    assert records[CODE]["bought"] == records[CODE]["sold"] == total.loc[total.qty > 0, "qty"].sum()
    equal(records[CODE]["pnl"], -(total.price*total.qty+total.fee).sum()+records[CODE]["income"])
    audit_orders(m, r, orders, fills)
    focus = total.loc[total.date <= CLEAR]
    assert focus.loc[focus.qty > 0, "qty"].sum() == r.bought and focus.qty.sum() == 0
    assert not records[CODE]["income"]
    equal(-(focus.price*focus.qty+focus.fee).sum(), r.net)
    dates = focus.loc[focus.qty > 0, "date"]
    assert dates.min() == r.first and dates.max() == r.last
    assert r.missing == daily.missing.sum() and r.stranded == daily.stranded.sum()
    assert log.loc[log.day == "2026-06-11", "positive"].tolist() == [0]
    assert log.loc[log.day == "2026-06-12", "refill"].tolist() == [0]
    if r.mode == "day":
        for table in ("minutes", "daily", "orders", "fills"):
            file = table+".csv"
            assert (dest/file).read_bytes() == (dest.parent/"episode"/file).read_bytes()
    return focus.assign(rule=r.rule, age=r.age, rest=r.rest, provider=r.provider, mode=r.mode)


def compare(cases, prior):
    output = []
    for key, group in cases.groupby(KEYS):
        assert set(group["mode"]) == set(MODES) and len(group) == len(MODES)
        old = prior.loc[key]
        assert set(old.pool) == {"original", "turn7"} and len(old) == 2
        base = old.set_index("pool")
        control = group.set_index("mode").loc["control"]
        equal(control.cash, base.at["turn7", "cash"])
        equal(control.initial, base.at["original", "opening"])
        equal(control.initial, base.at["turn7", "opening"])
        original = base.at["original", "cash"]
        for r in group.itertuples():
            equal(r.initial, control.initial)
            equal(r.opening, control.opening)
            equal(r.cash-control.cash, r.change)
            direct = r.net-control.net
            other = r.clear-control.clear-direct
            later = (r.cash-r.clear)-(control.cash-control.clear)
            equal(direct+other+later, r.change)
            output.append(dict(**dict(zip(KEYS, key, strict=True)), mode=r.mode,
                               before=control.cash-original, after=r.cash-original, shares=r.bought,
                               share_change=r.bought-control.bought, missing_change=r.missing-control.missing,
                               tail_dd_change=r.dd_tail-control.dd_tail,
                               direct=direct, other=other, later=later, change=r.change))
    result = pd.DataFrame(output)
    for _, group in result.groupby(["rule", "age", "rest", "mode"]):
        fixed = group.set_index("provider").loc["fixed"]
        equal(fixed.before, fixed.after)
        result.loc[group.index, "fixed"] = fixed.after
    assert result.fixed.notna().all()
    result["reversed_before"] = result.fixed*result.before < 0
    result["reversed_after"] = result.fixed*result.after < 0
    return result


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    cases = get(OUT, "cases")
    assert len(cases) == 72 and not cases.duplicated(KEYS+["mode"]).any()
    codes = pd.read_csv(BASE/"members.csv", dtype=str).turn7.dropna().tolist()
    audit = OUT/"checks"
    audit.mkdir(exist_ok=True)
    cache, days = market_cache(codes, audit)
    market = assemble_pool("turn7", codes, cache, days)
    focus = pd.concat([audit_case(market, r) for r in cases.itertuples()], ignore_index=True)
    prior = get(ROOT/"v246", "accounts").set_index(KEYS).sort_index()
    pairs = compare(cases, prior)
    focus.to_csv(OUT/"focus.csv", index=False)
    pairs.to_csv(OUT/"pairs.csv", index=False)
    print(pairs.loc[pairs.reversed_before].round(2).to_string(index=False))
    print("orders", cases.orders.sum(), "fills", cases.fills.sum())
