# -*- coding: utf-8 -*-
# python Stragety/Impulse/stress_round314.py。V314.md。原105股41个已确认首轮，3万和5万同本金。
# 各项独立与联合执行压力。原急跌12日、确认后追加，急涨3日，期满只卖。无交易接口。
import csv
from dataclasses import dataclass
from hashlib import sha256
import json
import math
import statistics
from types import ModuleType
from zipfile import ZipFile, ZIP_DEFLATED

from bundle_round312 import SOURCE, DIGEST
from paired_pool307 import confirm, rank, read, quote
from paper_review296 import allocation, ceiling, quotes
from refill_risk308 import intraday
from single_exit306 import ROOT, mark
from trial_cash310 import market, ordered, risk


OUT = ROOT/"v314"


@dataclass(frozen=True)
class Scenario:
    name: str
    minimum: int = 5
    extra: float = .00152
    delay: bool = False
    capacity: float = .01
    strict: bool = False
    lost: bool = False

    def costs(self, gross, tax=0.):
        return 0. if not gross else gross*(self.extra+tax)+max(self.minimum, .0003*gross)

    def debit(self, gross):
        return gross+self.costs(gross)

    def floors(self, data, names):
        values = {c: math.ceil(self.debit(ceiling(data[c], 1)*100)*102+1e-6) for c in sorted(names)}
        return {c: n/100 for c, n in values.items()}, sum(values.values())/100


PLAN = (Scenario("base"), Scenario("minimum", minimum=10), Scenario("impact", extra=.00252),
        Scenario("delay", delay=True), Scenario("half", capacity=.005), Scenario("limit", strict=True),
        Scenario("lost", lost=True), Scenario("joint", 10, .00252, True, .005, True, True))


def save(name, rows):
    with (OUT/(name+".csv")).open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def constrained(q, side, policy):
    single = q["low"] == q["high"]
    move = q["close"]/q["ref"]-1
    return (single and abs(move) > .045) or (policy.strict and (single or side*move >= .093))


def cap(q, requested, policy):
    volume = int(q["volume"]*policy.capacity)
    return requested if volume >= requested else volume//100*100


def process(o, q, label, tax, a, policy):
    assert o["last"] == label-1 and o["start"] <= label <= o["start"]+10
    o["last"] = label
    side = o["side"]
    code = o["code"]
    price = q["high"] if side > 0 else q["low"]
    count = cap(q, o["qty"]-o["filled"], policy)
    if o["lost"] or (policy.delay and label == o["start"]) or q["outside"] or constrained(q, side, policy):
        count = 0
    if count and side*(price-o["limit"]) <= 1e-9:
        gross = count*price
        o["gross"] += gross
        total_cost = policy.costs(o["gross"], tax if side == -1 else 0.)
        fee = total_cost-o["fees"]
        o["fees"] = total_cost
        o["deals"][str(label)] = [count, price, fee]
        o["filled"] += count
        a["cash"] -= side*gross+fee
        pos = a["pos"]
        pos[code] = pos.get(code, 0)+side*count
        if not pos[code]:
            del pos[code]
        if side > 0:
            a["budget"][code] -= gross+fee
            assert a["budget"][code] >= -1e-5
        else:
            a["free"][code] -= count
            assert a["free"][code] >= 0
        assert a["cash"] >= -1e-5
    if o["qty"] == o["filled"] or label == o["start"]+10:
        o["final"] = o["filled"]
        o["closed"] = label+2


def submit(s, a, minute, data, buyers, policy):
    orders = a["orders"]
    pending = {o["code"] for o in orders.values() if o["closed"] is None}
    sellers = set(a["pos"])-set(s["targets"])
    if sellers:
        names = sellers-pending
        side = -1
    elif buyers and not pending and 41 <= minute <= 60:
        names = buyers
        side = 1
        if minute == 41:
            a["budget"] = allocation(s, a, data, names, policy.floors)
        if a["budget"] is None:
            return
    else:
        return
    total = 0.
    for c in sorted(names):
        prior = [o for o in orders.values() if o["code"] == c]
        if c in a["exhausted"] or any(o["filled"] < o["qty"] and minute-o["start"] <= 5 for o in prior):
            continue
        q = data[c]
        if not q["volume"]:
            continue
        price = ceiling(q, side)
        if side == 1:
            room = a["budget"][c]
            want = int(room/(price*100))*100
            while want > 0 and policy.debit(want*price) > room:
                want -= 100
            if not want:
                a["exhausted"].append(c)
                continue
        else:
            want = min(a["free"][c], a["pos"][c])
        qty = cap(q, want, policy)
        if not qty:
            continue
        if q["outside"]:
            raise ValueError("申请时量价不符 "+s["day"]+" "+c)
        if side == 1:
            total += policy.debit(qty*price)
        key = "I"+s["day"]+str(minute)+c
        assert key not in orders
        orders[key] = dict(code=c, side=side, start=minute, qty=qty, limit=price, lost=policy.lost and not prior,
                           filled=0, gross=0., fees=0., deals={}, last=minute-1, final=None, closed=None)
    assert total <= a["cash"]+1e-5


def execute(desk, i, s, a, policy):
    is_buy = bool(s["targets"])
    buyers = set(s["targets"])
    if not s.get("refill"):
        buyers -= set(s["opening"])
    m = desk.m
    orders = a["orders"]
    names = set(s["targets"]) | set(s["opening"])
    refs = {c: float(m.reference[i, desk.index[c]]) for c in sorted(names)}
    end = 60 if is_buy else 99
    for minute in range(41 if is_buy else 40, end+13):
        pending = [o for o in orders.values() if o["closed"] is None]
        needed = buyers-set(a["exhausted"]) if is_buy else a["pos"]
        if not pending and (minute > end or not needed):
            break
        label = minute-2
        data = {c: quote(m.bars[i, label, desk.index[c]], ref) for c, ref in refs.items()}
        quotes(data, refs)
        for o in pending:
            if label >= o["start"]:
                process(o, data[o["code"]], label, float(m.sell_tax[i]), a, policy)
        if minute <= end:
            submit(s, a, minute, data, buyers, policy)
    assert all(o["final"] == o["filled"] and o["closed"] for o in orders.values())
    s.update(orders=orders, cash=a["cash"], positions=a["pos"], free=a["free"])
    return s


def replay(desk, marks, row, policy):
    start = row["start"]
    capital = int(row["cents"])/100
    first = desk.days.index(start)
    mode = row["mode"]
    names = row["names"].split()
    ranked = rank(desk.m, first)
    assert ranked[0] == mode and ranked[1][:5] == names
    length = 12 if mode == "dip" else 3
    state = dict(positions={}, due={}, locks={}, cash=capital)
    confirmed = False
    states = []
    grids = []
    counts = []
    for i in range(first, desk.days.index("20260728")+1):
        t = i-first
        entry = desk.open(i, state)
        if t < length:
            if t == 3:
                confirmed = confirm(desk.m, i)
            entry[0].update(targets=names, mode=mode, refill=confirmed and t == 3,
                            exposure=.5 if mode == "dip" and not confirmed else 1.)
        state = execute(desk, i, *entry, policy)
        if t < length:
            counts.append(len(state["positions"]))
        states.append(state)
        rec = mark(desk.m, i, desk.index, state, start, "hold" if t < length else "exit")
        grids.append(intraday(state, marks, i, rec))
        if t >= length and not state["positions"] and not state["due"] and not state["locks"]:
            break
    days = [s["day"] for s in states]
    done = not (state["positions"] or state["due"] or state["locks"])
    orders = [o for s in states for o in s["orders"].values()]
    first_qty = {o["code"]: o["qty"] for o in states[0]["orders"].values() if o["start"] == 41}
    delta = state["cash"]-capital if done else None
    summary = dict(start=start, mode=mode, cash=int(capital), scenario=policy.name, end=days[-1], settled=int(done),
                   first=counts[0], full=int(max(counts)==5), misses=sum(5-v for v in counts),
                   request=ordered(names, first_qty), first_qty=ordered(names, states[0]["positions"]),
                   final_qty=ordered(names, states[length-1]["positions"]), exit_days=len(days)-length,
                   orders=len(orders), fills=sum(len(o["deals"]) for o in orders),
                   no_fill=sum(not o["filled"] for o in orders), partial=sum(0 < o["filled"] < o["qty"] for o in orders),
                   lost=sum(o["lost"] for o in orders), fees=math.fsum(o["fees"] for o in orders),
                   net=delta, pct=100*delta/capital if done else None, **risk(capital, days, grids))
    return {k: round(v, 8) if isinstance(v, float) else v for k, v in summary.items()}, states


def summarize(rows):
    out = []
    for capital in (30000, 50000):
        for mode in ("all", "dip", "jump"):
            for part in ("all", "early", "late"):
                group = [r for r in rows if r["cash"] == capital and mode in ("all", r["mode"]) and
                         part in ("all", "early" if r["start"] < "20240101" else "late")]
                for p in PLAN:
                    g = [r for r in group if r["scenario"] == p.name]
                    points = sorted(r["pct"] for r in g if r["settled"])
                    complete = len(points) == len(g)
                    out.append(dict(cash=capital, mode=mode, period=part, scenario=p.name, starts=len(g),
                                    settled=len(points), orders=sum(r["orders"] for r in g),
                                    fills=sum(r["fills"] for r in g), no_fill=sum(r["no_fill"] for r in g),
                                    missing_first=sum(r["first"] < 5 for r in g), missing_ever=sum(1-r["full"] for r in g),
                                    mean=round(statistics.mean(points), 7) if complete else "",
                                    without_top=round(statistics.mean(points[:-1]), 7) if complete else "",
                                    worst=min(points) if complete else "", losses=sum(x < 0 for x in points),
                                    drawdown=min(r["dd"] for r in g), max_exit=max(r["exit_days"] for r in g)))
    return out


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    raw = SOURCE.read_text(encoding="utf8")
    assert sha256(raw.encode()).hexdigest() == DIGEST
    native = ModuleType("v312")
    exec(compile(raw, SOURCE.name, "exec"), native.__dict__)
    materials = market(native)
    print("verified 106 x 1437 x 241", flush=True)
    cases = [r for r in read("V312_rounds.csv") if r["history"] == "full" and r["start"] == r["first"]
             and r["cents"] in ("3000000", "5000000")]
    assert len(cases)==82 and set(r["start"] for r in cases)=={r["first"] for r in read("V313_entries.csv") if int(r["full"])}
    original = {(r["start"], int(float(r["cash"]))): r for r in read("V310_paths.csv") if r["kind"] == "fixed"}
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    with ZipFile(OUT/"states.zip", "w", compression=ZIP_DEFLATED) as archive:
        for case in cases:
            for p in PLAN:
                result = replay(*materials, case, p)
                r = result[0]
                ref = original[r["start"], r["cash"]]
                if p.name == "base":
                    for key in ("first_qty", "final_qty", "request", "end"):
                        assert r[key] == ref[key], (r["start"], key)
                    for key in ("net", "fees", "dd"):
                        assert abs(r[key]-float(ref[key])) < 1e-5, (r["start"], key)
                    assert int(case["orders"]) == r["orders"] and int(case["fills"]) == r["fills"]
                    assert abs(float(case["net"])-r["net"]) < 1e-5
                key = f"{r['start']}_{r['cash']}_{p.name}.json"
                archive.writestr(key, json.dumps(result[1], ensure_ascii=False, sort_keys=True, allow_nan=False))
                rows.append(r)
    save("paths", rows)
    save("summary", summarize(rows))
    print("paths", len(rows), "settled", sum(r["settled"] for r in rows))


if __name__ == "__main__":
    run()
