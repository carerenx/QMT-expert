# -*- coding: utf-8 -*-
# python Stragety/Impulse/capital332.py  见V332.md。离线核对相邻本金、原105双向、急跌12日、急涨3日。
# 旧段首轮及连续账户以V331净额口径重放。单列11月19日，基准及联合压力，不寻优。
from math import fsum

from check_continuous315 import inspect
from check_stress314 import audit
import continuous315 as sim
from late329 import load
from main_data import ROOT
from paired_pool307 import read
from reference331 import materials, save
from replay318 import Portfolio
from round329 import scenario
from starts329 import compute
import stress_round314 as st


OUT = ROOT / "v332"
OFFSETS = (0, -1, 1, -10, 10, -100, 100, -1000, 1000)
CAPITALS = (30000, 50000)
POLICIES = (st.PLAN[0], st.PLAN[-1])


def history(tape):
    # No order key alone denotes a trade. Preserve time, quantity, actual price and commission.
    return {(s["day"], key, int(t)): (o["side"], *fill) for s in tape
            for key, o in s["orders"].items() for t, fill in o["deals"].items()}


def difference(base, current):
    changed = sorted(k for k in set(base) | set(current) if base.get(k) != current.get(k))
    return len(changed), changed[0][0] if changed else ""


def result(kind, center, r, tape, references):
    key = (kind, center, r["scenario"], r["start"])
    cash = r["cash"]
    deals = history(tape)
    assert len(deals) == r["fills"]
    net = r["net"] if kind != "continuous" else r["final"]-cash
    if cash == center:
        assert key not in references
        references[key] = (deals, net, r["dd"])
    old = references[key]
    changed = difference(old[0], deals)
    assert changed[0] or abs(net-old[1]) < .00001
    return dict(kind=kind, center=center, offset=cash-center, cash=cash, scenario=r["scenario"],
                start=r["start"], mode=r.get("mode", "both"), end=r["end"], days=len(tape),
                seats=r.get("first", ""), orders=r["orders"], fills=len(deals), changed=changed[0],
                first_difference=changed[1], net=round(net, 6), net_change=round(net-old[1], 6),
                pct=round(100*net/cash, 8), dd=round(r["dd"], 8), dd_change=round(r["dd"]-old[2], 8))


def summarize(rows):
    out = []
    for center in CAPITALS:
        for offset in OFFSETS:
            for plan in POLICIES:
                for mode in ("dip", "jump"):
                    sample = [r for r in rows if r["center"] == center and r["offset"] == offset
                              and r["scenario"] == plan.name and r["mode"] == mode and r["kind"] == "single"]
                    values = sorted(r["pct"] for r in sample)
                    n = len(values)
                    assert n == (19 if mode == "dip" else 22)
                    out.append(dict(center=center, offset=offset, cash=center+offset, scenario=plan.name,
                                    mode=mode, n=n, changed=sum(bool(r["changed"]) for r in sample),
                                    full=sum(r["seats"] == 5 for r in sample),
                                    zero=sum(not r["fills"] for r in sample),
                                    positive=sum(r["net"] > 0 for r in sample),
                                    mean=round(fsum(values)/n, 8), without_top=round(fsum(values[:-1])/(n-1), 8),
                                    worst=values[0], dd=min(r["dd"] for r in sample)))
    return out


def verify(rows):
    previous = {(r["kind"], int(r["cash"]), r["scenario"], r["start"]): r for r in read("V331_effects.csv")}
    late = {(int(r["cash"]), r["scenario"]): r for r in read("V329_stress.csv")}
    for r in rows:
        if r["offset"]:
            continue
        if r["kind"] == "late":
            ref = late[r["cash"], r["scenario"]]
            assert int(ref["first"]) == r["seats"]
            amount = ref["net"]
            dd = ref["dd"]
        else:
            ref = previous[r["kind"], r["cash"], r["scenario"], r["start"]]
            amount = ref["new_net"]
            dd = ref["new_dd"]
        assert int(ref["fills"]) == r["fills"] and int(ref["orders"]) == r["orders"]
        assert abs(float(amount)-r["net"]) < .00001 and abs(float(dd)-r["dd"]) < .00001


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    markets, marks = materials(export=False)
    old = Portfolio(markets["net"])
    signals = sim.prepare(old)
    starts = sorted({r["first"] for r in read("V313_entries.csv") if int(r["full"])})
    late = load()[0]
    port = Portfolio(late)
    recent = compute(late)
    assert {r["first"] for r in recent[1] if r["first"]} == {"20261119"}
    quotes = {c: dict(price=late.bars[:, :, j, 3], traded=late.bars[:, :, j, 4] > 0)
              for j, c in enumerate(late.codes)}
    rows = []
    references = {}
    for center in CAPITALS:
        for plan in POLICIES:
            for offset in OFFSETS:
                capital = center+offset
                for start in starts:
                    mode, names = signals[old.days.index(start)]
                    case = dict(start=start, cents=capital*100, mode=mode, names=" ".join(names))
                    row, tape = st.replay(old, marks, case, plan)
                    assert row["settled"]
                    audit(tape, row, case, old.m, old.days, old.iso, old.index)
                    rows.append(result("single", center, row, tape, references))
                tape = sim.replay(old, marks, signals, capital, "both", plan)
                row = sim.metrics(old, marks, (capital, plan.name, "both"), tape, len(tape)-1)[0]
                inspect(row, tape, old, marks, signals)
                rows.append(result("continuous", center, row, tape, references))
                row, tape = scenario(port, quotes, recent[0], "20261119", capital, plan)
                assert row["settled"] and row["verified_fills"] == row["fills"]
                rows.append(result("late", center, row, tape, references))
            print("checked", center, plan.name, len(rows), flush=True)
    assert len(rows) == 1548 and len(references) == 172
    verify(rows)
    for kind in ("single", "continuous", "late"):
        save(kind, [r for r in rows if r["kind"] == kind], OUT)
    save("summary", summarize(rows), OUT)


if __name__ == "__main__":
    run()
