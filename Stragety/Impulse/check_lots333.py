# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_lots333.py  V333.md。验证42份10:09历史输入和首批申请区间。
# 原双方向持仓规则不动，空仓急跌半仓、急涨全仓。只读旧原始包，首批以外的撮合不在本工具中推断。
import csv

from capital332 import CAPITALS, OFFSETS, POLICIES
from gap320 import native
from late329 import load
from lots333 import Lots, money, read_input
from main_data import ROOT
from paired_pool307 import rank, read
from reference331 import materials, save
from replay318 import Portfolio
from starts329 import compute
import stress_round314 as st


OUT = ROOT / "v333"


def inputs():
    past = Portfolio(materials(export=False)[0]["net"])
    fresh = Portfolio(load()[0])
    starts = sorted({r["first"] for r in read("V313_entries.csv") if int(r["full"])})
    assert len(starts) == 41
    assert {r["first"] for r in compute(fresh.m)[1] if r["first"]} == {"20261119"}
    for date in starts+["20261119"]:
        desk = fresh if date == "20261119" else past
        i = desk.days.index(date)
        mode, order = rank(desk.m, i)
        quotes = {}
        rows = []
        for c in order[:5]:
            j = desk.index[c]
            q = st.quote(desk.m.bars[i, 39, j], float(desk.m.reference[i, j]))
            assert not q["outside"] and q["volume"].is_integer()
            quotes[c] = q
            price = st.ceiling(q, 1)
            rows.append(dict(day=date, time="10:09", mode=mode, code=c, limit=format(price, ".2f"),
                             volume=int(q["volume"])))
        save(date, rows, OUT)
        source = read_input(OUT/(date+".csv"))
        assert source[:2] == (date, mode)
        yield date, mode, quotes, source[2]


def requests(day, mode, quotes, cents, policy, model=None):
    state = dict(day=day, exposure=.5 if mode == "dip" else 1., targets=list(quotes), opening={},
                 positions={}, orders={}, refill=False, exhausted=[], halt=False, last=40,
                 refs={c: r["ref"] for c, r in quotes.items()})
    if model is not None:
        orders = model.propose(state, 41, quotes, cents/100, {})
    else:
        account = dict(orders={}, cash=cents/100, pos={}, budget=None, exhausted=[])
        st.submit(state, account, 41, quotes, set(quotes), policy)
        orders = account["orders"].values()
    qty = dict.fromkeys(quotes, 0)
    for order in orders:
        qty[order["code"]] = order["qty"]
    return qty


def assess(model, lots, policy, date, mode, quotes, points, offsets):
    differences = []
    for cents in sorted(points):
        quantities = lots.interval(cents)[2]
        for label, engine in (("V314", None), ("V312", model)):
            if engine is not None and policy.name != "base":
                continue
            actual = requests(date, mode, quotes, cents, policy, engine)
            assert lots.legacy(cents, engine is None) == actual, (date, cents, label, actual)
            if actual != quantities:
                for c in actual:
                    if actual[c] != quantities[c]:
                        differences.append(dict(start=date, scenario=policy.name, model=label, cash=money(cents),
                                                principal=int(cents in offsets), code=c, exact=quantities[c],
                                                submitted=actual[c]))
    return differences


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    frozen = native()
    later = {(r["start"], r["scenario"], int(r["cash"])): r for file in ("V332_single.csv", "V332_late.csv")
             for r in read(file)}
    rows = []
    endpoints = []
    diff = []
    for date, mode, quotes, parsed in inputs():
        for policy in POLICIES:
            lots = Lots(mode, parsed, policy.name)
            points = set()
            offsets = set()
            if lots.switch is not None:
                points.update((lots.switch-1, lots.switch, lots.switch+1))
            for center in CAPITALS:
                original = lots.interval(center*100)[2]
                for offset in OFFSETS:
                    amount = center+offset
                    cash = amount*100
                    offsets.add(cash)
                    low, high, qty = lots.interval(cash)
                    assert low <= cash and (high is None or cash <= high)
                    points.update((cash, low))
                    if low:
                        assert lots.interval(low-1)[2] != qty
                        points.update((low-1, low+1))
                    if high is not None:
                        assert lots.interval(high)[2] == qty and lots.interval(high+1)[2] != qty
                        points.update((high-1, high, high+1))
                    assert lots.interval(low)[2] == qty
                    rec = later.pop((date, policy.name, amount))
                    rows.append(dict(start=date, mode=mode, scenario=policy.name, center=center, offset=offset,
                                     cash=amount, lower=money(low), upper="" if high is None else money(high),
                                     down=money(cash-low), up="" if high is None else money(high-cash),
                                     names=" ".join(qty), request=" ".join(map(str, qty.values())),
                                     seats=sum(q > 0 for q in qty.values()), first_changed=int(original != qty),
                                     fills_changed=int(int(rec["changed"]) > 0), net_change=rec["net_change"]))
            found = assess(frozen, lots, policy, date, mode, quotes, points, offsets)
            diff.extend(found)
            endpoints.append(dict(start=date, scenario=policy.name, points=len(points),
                                  original_points=len(offsets), checks=len(points)*(1+(policy.name == "base")),
                                  mismatch=len(found), principal_mismatch=sum(r["principal"] for r in found)))
    assert len(rows) == 1512 and len(endpoints) == 84 and not later
    save("intervals", rows, OUT)
    save("checks", endpoints, OUT)
    with (OUT/"differences.csv").open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, "start scenario model cash principal code exact submitted".split(),
                                lineterminator="\n")
        writer.writeheader()
        writer.writerows(diff)
    print("cases", len(rows), "checks", sum(r["checks"] for r in endpoints), "differences", len(diff))


if __name__ == "__main__":
    run()
