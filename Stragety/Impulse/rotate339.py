# -*- coding: utf-8 -*-
# python Stragety/Impulse/rotate339.py。见V339.md。轮换已知机会序号，仅事后检验，不能用于实盘。
# 把到期急涨的参与位置在全部可开急涨中循环平移，未选时等三天。急跌12日第4日确认不变。
# 原105、3万与5万各按基准和联合压力连续重放，检查全期、分段、逐笔资金和分钟回撤。
from collections import Counter
from statistics import median
from types import FunctionType

import check_continuous315 as audit
from continuous315 import CAPITALS, PLAN, event_dates, metrics, prepare, replay, schedule
from main_data import ROOT
from paired_pool307 import read
from reference331 import materials, save
from replay318 import Portfolio


OUT = ROOT/"v339"


def calendar(days, signals):
    events = []
    kept = []
    previous = {}
    for i, signal in signals.items():
        switch = previous.get("mode") in ("dip", "jump") and not previous["left"]
        previous = schedule(previous, signal, "both" if switch else "wait")
        if previous["event"] == "jump":
            kept.append(len(events))
        if previous["event"] in ("jump", "skip"):
            events.append(days[i])
    return events, kept


def rotate(events, kept):
    size = len(events)
    if not size or len(set(events)) != size or not kept or len(set(kept)) != len(kept):
        raise ValueError("invalid dates or positions")
    if any(i not in range(size) for i in kept):
        raise ValueError("outside calendar")
    result = [sorted(events[(i+k) % size] for i in kept) for k in range(size)]
    assert Counter(d for dates in result for d in dates) == dict.fromkeys(events, len(kept))
    return result


def review(row, tape, desk, marks, signals, events, kept, offset):
    # Check the ordinal of each available jump directly against the unshifted positions.
    seen = []

    def timing(s, i, arm, ready, active, ref, m):
        assert arm == "rotate"
        participate = False
        if i >= ready and ref[i][0] == "jump":
            participate = (len(seen)-offset) % len(events) in kept
            if not offset:
                assert participate == (active is not None and i == ready)
            seen.append(s["day"])
        return audit.check_signal(s, i, "both" if participate else "wait", ready, active, ref, m)

    namespace = dict(audit.inspect.__globals__, check_signal=timing)
    check = FunctionType(audit.inspect.__code__, namespace)
    counts = check(row, tape, desk, marks, signals)
    assert seen == events and counts["final"] == row["final"]
    return counts


def compare(rows):
    ref = rows[0]
    control = rows[1:]
    assert ref["shift"] == 0 and len(rows) == len(set(r["shift"] for r in rows))
    result = dict(cash=ref["cash"], scenario=ref["scenario"])
    for k in ("final", "fees", "dd", "early", "late", "gross", "buy_trades"):
        other = median(r[k] for r in control)
        result[k] = ref[k]
        result[k+"_median"] = other
        result[k+"_edge"] = round(ref[k]-other, 7)
    result.update(rank=1+sum(r["final"] > ref["final"] for r in control),
                  tied=sum(r["final"] == ref["final"] for r in control),
                  at_least=sum(r["final"] >= ref["final"] and r["dd"] >= ref["dd"] for r in control),
                  min_cash=min(r["final"] for r in control), max_cash=max(r["final"] for r in control))
    return result


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    markets, marks = materials(export=False)
    desk = Portfolio(markets["net"])
    signals = prepare(desk)
    events, kept = calendar(desk.days, signals)
    shifts = rotate(events, kept)
    assert len(events) == 28 and len(kept) == 4 and len(set(map(tuple, shifts))) == 28
    original = {(int(r["cash"]), r["scenario"]): r for r in read("V338_paths.csv")
                if not r["omit"] and r["arm"] == "roll"}
    rows = []
    summaries = []
    for cash in CAPITALS:
        for policy in (p for p in PLAN if p.name in ("base", "joint")):
            group = []
            for k, dates in enumerate(shifts):
                tape = replay(desk, marks, signals, cash, "wait", policy, override=dict.fromkeys(dates, "both"))
                assert event_dates(tape, "jump") == dates
                if not tape[-1]["clear"]:
                    raise ValueError(("未结清", cash, policy.name, k))
                row, years = metrics(desk, marks, (cash, policy.name, "rotate"), tape, len(tape)-1)
                assert row["jumps"] == 4 and row["skip"] == 24 and row["dips"] == 19
                counts = review(row, tape, desk, marks, signals, events, kept, k)
                if k == 0:
                    old = original[cash, policy.name]
                    assert all(str(v) == old[key] for key, v in row.items() if key != "arm")
                mid = next(s["nav"] for s in years if s["year"] == "2023")
                orders = [o for s in tape for o in s["orders"].values()]
                row.update(shift=k, selected=" ".join(dates), actions=counts["actions"],
                           buy_trades=sum(len(o["deals"]) for o in orders if o["side"] == 1),
                           gross=round(sum(o["gross"] for o in orders), 4),
                           early=round((mid/cash-1)*100, 7), late=round((row["final"]/mid-1)*100, 7))
                group.append(row)
            summaries.append(compare(group))
            rows.extend(group)
            print(cash, policy.name, len(rows), flush=True)
    assert len(rows) == 112
    save("paths", rows, OUT)
    save("summary", summaries, OUT)
    print(sum(r["fills"] for r in rows), "fills")


if __name__ == "__main__":
    run()
