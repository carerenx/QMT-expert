# -*- coding: utf-8 -*-
# python Stragety/Impulse/lead336.py  见V336.md。原105股急涨，早十日累积与剔除最大单日两套排名。
# 只做离线配对诊断，首轮持3日再只卖，原两档本金与基准、联合撮合。无实盘接口。
from math import fsum, prod
from statistics import mean, median

from check_stress314 import audit
from main_data import ROOT
from market335 import FIRST, observed, source
from paired_pool307 import rank, read
from reference331 import materials, save
from relative335 import dates, path
from replay318 import Portfolio
import stress_round314 as st


OUT = ROOT/"v336"


def trim(factors):
    assert len(factors) == 10 and all(v > 0 for v in factors)
    omit = factors.index(max(factors))
    return prod(factors[:omit]+factors[omit+1:])


def sort_both(factors, expected):
    original = sorted(factors, key=lambda c: (-prod(factors[c]), c))
    assert original == expected
    alternative = sorted(factors, key=lambda c: (-trim(factors[c]), c))
    return {"base": original[:5], "trim": alternative[:5]}


def values(day, groups, outcomes, origin):
    first = groups["base"]
    other = groups["trim"]
    before = mean(outcomes[c] for c in first)
    after = mean(outcomes[c] for c in other)
    return dict(start=day, source=origin, original=" ".join(first), alternative=" ".join(other),
                overlap=len(set(first)&set(other)), before=round(before, 8), after=round(after, 8),
                change=round(after-before, 8))


def single(port, marks, day, names, capital, plan):
    assert len(set(names)) == len(names) == 5
    first = port.days.index(day)
    state = dict(positions={}, due={}, locks={}, cash=float(capital))
    tape = []
    grids = []
    for i in range(first, port.days.index("20260728")+1):
        entry = port.open(i, state)
        hold = i < first+3
        if hold:
            entry[0].update(targets=names, mode="jump", refill=False, exposure=1.)
        state = st.execute(port, i, *entry, plan)
        tape.append(state)
        rec = st.mark(port.m, i, port.index, state, day, "hold" if hold else "exit")
        grids.append(st.intraday(state, marks, i, rec))
        if not hold and not (state["positions"] or state["locks"] or state["due"]):
            break
    settled = not (state["positions"] or state["locks"] or state["due"]) and len(tape) > 3
    orders = [o for s in tape for o in s["orders"].values()]
    risk = st.risk(capital, [s["day"] for s in tape], grids)
    result = dict(start=day, mode="jump", cash=capital, scenario=plan.name, end=state["day"], settled=int(settled),
                  orders=len(orders), fills=sum(len(o["deals"]) for o in orders),
                  lost=sum(o["lost"] for o in orders), no_fill=sum(not o["filled"] for o in orders),
                  partial=sum(0 < o["filled"] < o["qty"] for o in orders), fees=fsum(o["fees"] for o in orders),
                  net=state["cash"]-capital if settled else None, dd=risk["dd"])
    reference = dict(names=" ".join(names), mode="jump")
    counts = audit(tape, result, reference, port.m, port.days, port.iso, port.index)
    result.update(actions=counts["actions"], first_seats=len(tape[0]["positions"]), days=len(tape))
    return result


def compare(first, other, reference):
    for k in ("orders", "fills", "actions", "days"):
        assert first[k] == int(reference[k])
    for k in ("net", "dd"):
        assert abs(first[k]-float(reference["new_"+k])) < .00001
    capital = first["cash"]
    base = 100*first["net"]/capital
    after = 100*other["net"]/capital if other.get("settled") else None
    return dict(start=first["start"], cash=capital, scenario=first["scenario"],
                before=round(base, 8), after=round(after, 8) if after is not None else "",
                change=round(after-base, 8) if after is not None else "", old_dd=round(first["dd"], 8),
                new_dd=round(other["dd"], 8) if after is not None else "", failure=other.get("failure", ""))


def summarize(rows):
    results = []
    for cash in (30000, 50000):
        for plan in ("base", "joint"):
            for segment in ("all", "early", "late"):
                group = [r for r in rows if r["cash"] == cash and r["scenario"] == plan and
                         segment in ("all", "early" if r["start"] < "20240101" else "late")]
                pairs = [r for r in group if r["after"] != ""]
                gaps = sorted(r["change"] for r in pairs)
                assert len(pairs) > 3
                benefits = sorted(r["after"] for r in pairs)
                results.append(dict(cash=cash, scenario=plan, period=segment, n=len(group), paired=len(pairs),
                                    original=round(mean(r["before"] for r in pairs), 7),
                                    alternative=round(mean(benefits), 7), delta=round(mean(gaps), 7),
                                    median=round(median(gaps), 7), wins=sum(x > 0 for x in gaps),
                                    ties=gaps.count(0), trim3=round(mean(gaps[:-3]), 7),
                                    without_best=round(mean(benefits[:-1]), 7),
                                    old_dd=min(r["old_dd"] for r in pairs), new_dd=min(r["new_dd"] for r in pairs)))
    return results


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    markets, marks = materials(export=False)
    m = markets["net"]
    port = Portfolio(m)
    baseline = {(r["start"], int(r["cash"]), r["scenario"]): r for r in read("V331_effects.csv")
                if r["kind"] == "single" and r["mode"] == "jump" and r["scenario"] in ("base", "joint")}
    assert len(baseline) == 88
    rows = []
    screens = []
    paths = []
    for event in dates()[0]:
        day = event["start"]
        i = port.days.index(day)
        mode, order = rank(m, i)
        assert mode == "jump"
        ratios = m.close[i-20:i-10]/m.reference[i-20:i-10]
        groups = sort_both({c: ratios[:, port.index[c]].tolist() for c in order}, order)
        returns = {c: path(m, i, port.index[c], 41)["pct"] for c in order}
        screens.append(values(day, groups, returns, "1m"))
        for capital in (30000, 50000):
            for plan in (st.PLAN[0], st.PLAN[-1]):
                result = {}
                for arm, picks in groups.items():
                    try:
                        record = single(port, marks, day, picks, capital, plan)
                    except ValueError as exc:
                        if arm == "base" or "申请时量价不符" not in str(exc):
                            raise
                        result[arm] = dict(failure=str(exc))
                        continue
                    result[arm] = record
                    paths.append(dict(arm=arm, names=" ".join(picks), **record))
                key = (day, capital, plan.name)
                rows.append(compare(result["base"], result["trim"], baseline.pop(key)))
    assert len(rows) == 88 and not baseline
    period, five, scores, ordered, issues = source()
    groups = sort_both(scores, ordered)
    assert all(c not in groups["base"]+groups["trim"] or d not in (period[0], period[-1]) or t not in (30, 40, 45)
               for d, c, t in issues)
    screens.append(values(FIRST.replace("-", ""), groups, {c: observed(period, five, c)[0] for c in ordered}, "5m"))
    save("screens", screens, OUT)
    save("paths", paths, OUT)
    save("pairs", rows, OUT)
    save("summary", summarize(rows), OUT)
    print("verified", len(paths), "paths", sum(r["fills"] for r in paths), "fills")


if __name__ == "__main__":
    run()
