# -*- coding: utf-8 -*-
# python Stragety/Impulse/omit341.py。V341.md。离线验证2021年原105急涨贡献，无行情及下单。
# 主日历从2021-01-04起。保持急跌12日、第4日确认和急涨3日计时，逐次漏一或两轮后重算至2026-07-28。
from itertools import combinations
from statistics import median
from types import FunctionType

import check_continuous315 as audit
import continuous315 as sim
from extend340 import bind, decision
from gap320 import native
from main_data import ROOT
from paired_pool307 import read
from reference331 import materials, save
from replay318 import Portfolio
from roll338 import choices, review


OUT = ROOT/"v341"


def variants(days):
    if len(set(days)) != len(days) or days != sorted(days) or any(x[:4] != "2021" for x in days):
        raise ValueError("invalid jump dates")
    for n in (1, 2):
        yield from combinations(days, n)


def check(row, book, desk, marks, signals, excluded):
    if row["arm"] in ("both", "roll"):
        return review(row, book, desk, marks, signals, "")

    def timing(s, i, arm, ready, active, ref, m):
        skip = s["day"] in excluded
        if skip:
            assert i >= ready and s["trigger"] == "jump"
        return audit.check_signal(s, i, "wait" if skip else "both", ready, active, ref, m)

    namespace = dict(audit.inspect.__globals__, check_signal=timing)
    return FunctionType(audit.inspect.__code__, namespace)(row, book, desk, marks, signals)


def validate(row, previous):
    for field in ("start", "end", "days", "final", "dd", "orders", "fills", "fees", "jumps", "dips"):
        assert str(row[field]) == previous[field], (field, previous[field], row[field])


def common_after(base, trial, start):
    assert base[:start] == trial[:start]
    assert trial[start]["event"] == "skip" and base[start]["event"] == "jump"
    return next(i for i in range(start+1, len(base)) if base[i]["clear"] and trial[i]["clear"])


def summary(group, size, endpoint):
    key = "year" if endpoint == "20211231" else "full"
    early = key == "year"
    records = [x for x in group if x["arm"] == "omit" and x["size"] == size]
    assert len(records) == (10 if size == 1 else 45)
    a = group[0]
    b = group[1]
    r = group[2]
    assert (a["arm"], b["arm"], r["arm"]) == ("both", "restore", "roll")
    assert not early or b[key] == r[key]
    worst = min(records, key=lambda x: x[key])
    edge = [x[key]-b[key] for x in records]
    return dict(cash=a["cash"], scenario=a["scenario"], endpoint=endpoint, size=size,
                both=a[key], restore=b[key], roll=r[key], a_minus_b=round(a[key]-b[key], 6),
                b_minus_r=round(b[key]-r[key], 6), a_minus_r=round(a[key]-r[key], 6),
                count=len(records), above_restore=sum(x > 0 for x in edge),
                above_roll=sum(x[key] > r[key] for x in records), minimum=round(min(edge), 6),
                median=round(median(edge), 6), maximum=round(max(edge), 6), weakest=worst["omitted"])


def study(desk, marks, signals, original, cash, policy):
    first = min(signals)
    start = desk.days[first]
    y = desk.days.index("20211231")-first
    engine = bind(sim.replay, start)
    measure = bind(sim.metrics, start)
    base = engine(desk, marks, signals, cash, "both", policy)
    dates = sim.event_dates(base[:y+1], "jump")
    assert len(dates) == 10
    early = set(dates)
    allowed = choices(desk.days, signals)
    assert not early.intersection(allowed)
    arms = [("both", ()), ("restore", tuple(dates)), ("roll", ())]
    arms.extend(("omit", pair) for pair in variants(dates))
    records = []
    for arm, missed in arms:
        if arm == "both":
            actual = base
        elif arm == "roll":
            actual = engine(desk, marks, signals, cash, "wait", policy, override=allowed)
        else:
            actual = engine(desk, marks, signals, cash, "both", policy, override=dict.fromkeys(missed, "wait"))
            assert sim.event_dates(actual, "skip") == list(missed)
        assert all(a["day"] == b["day"] and a["left"] == b["left"] for a, b in zip(base, actual, strict=True))
        assert sim.event_dates(actual, "dip") == sim.event_dates(base, "dip")
        assert actual[y]["clear"] and actual[-1]["clear"]
        year = measure(desk, marks, (cash, policy.name, arm), actual[:y+1], y)[0]
        full = measure(desk, marks, (cash, policy.name, arm), actual, len(actual)-1)[0]
        counts = check(full, actual, desk, marks, signals, missed)
        if arm in ("both", "roll"):
            validate(year, original[cash, policy.name, arm, "year"])
            validate(full, original[cash, policy.name, arm, "full"])
        rec = dict(cash=cash, scenario=policy.name, arm=arm, size=len(missed), omitted=" ".join(missed),
                   year=year["final"], full=full["final"], dd_year=year["dd"], dd=full["dd"],
                   fees_year=year["fees"], fees=full["fees"], actions=counts["actions"],
                   orders=counts["orders"], fills=counts["fills"], jumps=full["jumps"],
                   adjacent="", first_flat="", first_edge="", last_flat="", last_edge="")
        if missed:
            indexes = [desk.days.index(d)-first for d in missed]
            idx = common_after(base, actual, indexes[0])
            j = next(j for j in range(indexes[-1]+1, y+1) if base[j]["clear"] and actual[j]["clear"])
            rec.update(adjacent=sum(i > 0 and base[i-1]["mode"] != "cash" for i in indexes),
                       first_flat=base[idx]["day"], first_edge=round(base[idx]["cash"]-actual[idx]["cash"], 6),
                       last_flat=base[j]["day"], last_edge=round(base[j]["cash"]-actual[j]["cash"], 6))
        records.append(rec)
    for item in records:
        for field in ("year", "full"):
            item[field+"_vs_restore"] = round(item[field]-records[1][field], 6)
            item[field+"_vs_roll"] = round(item[field]-records[2][field], 6)
            item[field+"_effect"] = round(records[0][field]-item[field], 6)
    return records


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    markets, marks = materials(export=False)
    desk = Portfolio(markets["net"])
    q = native()
    signals = {i: decision(q, desk, i) for i in range(desk.days.index("20210104"), desk.days.index("20260728")+1)}
    original = {(int(r["cash"]), r["scenario"], r["arm"], r["period"]): r for r in read("V340_paths.csv")
                if r["span"] == "main"}
    comparisons = {(int(r["cash"]), r["scenario"], r["period"]): r for r in read("V340_compare.csv")
                   if r["span"] == "main"}
    rows = []
    table = []
    for cash in sim.CAPITALS:
        for policy in (p for p in sim.PLAN if p.name in ("base", "joint")):
            result = study(desk, marks, signals, original, cash, policy)
            rows.extend(result)
            for size in (1, 2):
                for end in ("20211231", "20260728"):
                    item = summary(result, size, end)
                    prior = comparisons[cash, policy.name, "year" if end == "20211231" else "full"]
                    assert abs(item["a_minus_b"]+item["b_minus_r"]+float(prior["vs_both"])) < .00001
                    table.append(item)
            print(cash, policy.name, len(rows), flush=True)
    assert len(rows) == 232 and len(table) == 16
    save("summary", table, OUT)
    save("paths", rows, OUT)
    print("orders", sum(r["orders"] for r in rows), "fills", sum(r["fills"] for r in rows))


if __name__ == "__main__":
    run()
