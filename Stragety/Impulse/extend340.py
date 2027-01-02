# -*- coding: utf-8 -*-
# python Stragety/Impulse/extend340.py。V340.md。仅离线，重算2021年初至2026年7月及年末独立34日。
# 原105与510300，十点急跌12日第4日确认，急涨3日。对照原双向、全等候、仅接续。
# 3万和5万各八种撮合，取共同结清日，保留原始终点。1月6日延迟启动仅作日历对照。
from collections import Counter
from math import prod
from types import FunctionType

import continuous315 as sim
from gap320 import native
from late329 import load as later
from main_data import ROOT
from paired_pool307 import rank, read
from reference331 import materials, save
from replay318 import Portfolio
from roll338 import choices, review
from starts329 import compute


OUT = ROOT/"v340"
ARMS = ("both", "wait", "roll")


def decision(q, desk, i):
    m = desk.m
    assert i >= 20 and desk.days[i-20] >= "20200101" and len(m.codes) == 106
    hist = {}
    snap = {}
    amount = m.amount.iloc[i-20:i].to_numpy()
    for j, c in enumerate(m.codes):
        hist[c] = list(zip(m.close[i-20:i, j], m.reference[i-20:i, j], amount[:, j], strict=True))
        bar = m.bars[i, 30, j]
        snap[c] = dict(close=float(bar[3]), ref=float(m.reference[i, j]), volume=float(bar[4]))
    reference = q.new_day(None, desk.days[i], desk.days[i-20:i], hist, snap, {})
    ratios = m.close[i-9:i, 0]/m.reference[i-9:i, 0]
    ten = m.bars[i, 30, 0, 3]/m.reference[i, 0]
    down = prod(ratios)*ten-1 < -.04
    up = prod(ratios[-2:])*ten-1 > .025
    mode = "dip" if down else "jump" if up else "cash"
    signal = (mode, [])
    if down or up:
        result = rank(m, i)
        assert mode == result[0]
        signal = (mode, result[1][:5])
    assert signal == (reference["mode"], reference["targets"]), desk.days[i]
    return signal


def postpone(days, signals, first):
    return {i: trigger if days[i] >= first else ("cash", []) for i, trigger in signals.items()}


def bind(fn, first):
    # V318 locks the research engine. Use local date constants without altering its module or files.
    return FunctionType(fn.__code__, dict(fn.__globals__, START=first), argdefs=fn.__defaults__)


def common(books, end):
    return next(i for i in range(end, -1, -1) if all(book[i]["clear"] for book in books.values()))


def launch(desk, marks, source, span, cutoffs):
    first = desk.days[min(source)]
    signals = postpone(desk.days, source, "20210106" if span == "delayed" else first)
    allowed = choices(desk.days, signals)
    engine = bind(sim.replay, first)
    measure = bind(sim.metrics, first)
    books = {}
    events = []
    actions = set()
    for cash in sim.CAPITALS:
        for policy in sim.PLAN:
            for arm in ARMS:
                mode = "wait" if arm == "roll" else arm
                overrides = allowed if arm == "roll" else None
                tape = engine(desk, marks, signals, cash, mode, policy, override=overrides)
                books[cash, policy.name, arm] = tape
                for s in tape:
                    for code, item in s["actions"].items():
                        actions.add((s["day"], code, item[0], item[2], item[3], round(item[4], 6), item[5]))
    for arm in ARMS:
        tape = books[30000, "base", arm]
        dates = [(s["day"], s["event"]) for s in tape if s["event"]]
        for key, path in books.items():
            if key[2] == arm:
                assert [(s["day"], s["event"]) for s in path if s["event"]] == dates
        for idx, s in enumerate(tape):
            if s["event"]:
                events.append(dict(span=span, arm=arm, day=s["day"], event=s["event"],
                                   trigger=s["trigger"], targets=" ".join(s["targets"]),
                                   previous=tape[idx-1]["mode"] if idx else "cash"))
    print(span, "actions", sorted({(x[0], x[1]) for x in actions}), flush=True)
    evidence = [dict(span=span, day=d, code=c, held=n, extra=e, available=f, net=v, due=t)
                for d, c, n, e, f, v, t in sorted(actions)]
    rows = []
    for label, last in cutoffs:
        terminal = desk.days.index(last)-min(signals)
        stop = common(books, terminal)
        for key, tape in books.items():
            part = tape[:terminal+1]
            row = measure(desk, marks, key, part, stop)[0]
            audit = review(row, part[:stop+1], desk, marks, signals, "")
            assert audit["final"] == row["final"]
            row.update(span=span, period=label, terminal=last, terminal_cash=round(part[-1]["cash"], 6),
                       terminal_stocks=len(part[-1]["positions"]), terminal_due=round(sum(part[-1]["due"].values()), 6),
                       actions=audit["actions"], rollovers=audit["rollovers"], lost=audit["lost"],
                       no_fill=audit["no_fill"], partial=audit["partial"])
            rows.append(row)
        print(span, label, last, stop+1, "of", terminal+1, flush=True)
    return rows, events, evidence


def compare(rows):
    old = {(int(r["cash"]), r["scenario"], r["arm"]): r for r in read("V338_paths.csv") if not r["omit"]}
    late = {(int(r["cash"]), r["scenario"]): r for r in read("V329_stress.csv")}
    output = []
    grouped = {}
    for r in rows:
        grouped.setdefault((r["span"], r["period"], r["cash"], r["scenario"]), {})[r["arm"]] = r
        if r["period"] == "late":
            known = late[r["cash"], r["scenario"]]
            assert abs(r["final"]-r["cash"]-float(known["net"])) < 1e-5
            assert abs(r["dd"]-float(known["dd"])) < 1e-5
            assert all(r[k] == int(known[k]) for k in ("orders", "fills"))
    for key, arms in grouped.items():
        roll = arms["roll"]
        both = arms["both"]
        wait = arms["wait"]
        earlier = key[1] == "full"
        previous = old[key[2], key[3], "roll"]
        output.append(dict(span=key[0], period=key[1], cash=key[2], scenario=key[3],
                           end=roll["end"], dips=roll["dips"], jumps=both["jumps"], roll=roll["jumps"],
                           final=roll["final"], dd=roll["dd"],
                           vs_both=round(roll["final"]-both["final"], 6),
                           vs_wait=round(roll["final"]-wait["final"], 6),
                           risk_both=round(roll["dd"]-both["dd"], 7),
                           risk_wait=round(roll["dd"]-wait["dd"], 7),
                           vs_2022=round(roll["final"]-float(previous["final"]), 6) if earlier else "",
                           risk_2022=round(roll["dd"]-float(previous["dd"]), 7) if earlier else ""))
    return output


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    q = native()
    markets, marks = materials(export=False)
    desk = Portfolio(markets["net"])
    source = {i: decision(q, desk, i) for i in range(desk.days.index("20210104"), desk.days.index("20260728")+1)}
    assert all(source[i] == item for i, item in sim.prepare(desk).items())
    cutoffs = (("year", "20211231"), ("full", "20260728"))
    cases = [launch(desk, marks, source, span, cutoffs) for span in ("main", "delayed")]
    m = later()[0]
    port = Portfolio(m)
    raw = compute(m)[0]
    assert raw[0]["seed"] == "0" and raw[0]["day"] == "20261116" and len(raw) == 34
    observed = {i: decision(q, port, i) for i in range(m.start, len(m.days))}
    assert list(observed.values()) == [(r["mode"], r["names"].split()) for r in raw]
    current = {c: dict(price=m.bars[:, :, j, 3], traded=m.bars[:, :, j, 4] > 0) for j, c in enumerate(m.codes)}
    cases.append(launch(port, current, observed, "separate", (("late", "20261231"),)))
    outputs = [[row for case in cases for row in case[k]] for k in range(3)]
    assert len(outputs[0]) == 240
    comparisons = compare(outputs[0])
    save("compare", comparisons, OUT)
    for name, rows in zip(("paths", "events", "actions"), outputs, strict=True):
        save(name, rows, OUT)
    print("fills", Counter({period: sum(r["fills"] for r in outputs[0] if r["period"] == period)
                             for period in ("year", "full", "late")}))


if __name__ == "__main__":
    run()
