# -*- coding: utf-8 -*-
# python Stragety/Impulse/roll338.py。V338.md。离线分钟研究，无下单接口。
# 原105股十点急跌12日第4日确认，急涨3日只在上个目标期刚到期时参加。跳过仍等三天。
# 3万、5万完整连续重算。基准与联合另逐次漏一轮。V331净权益，V315原撮合及独立逐笔复核。
from types import FunctionType

import check_continuous315 as audit
from continuous315 import CAPITALS, PLAN, event_dates, metrics, prepare, replay, schedule
from main_data import ROOT
from paired_pool307 import read
from reference331 import materials, save
from replay318 import Portfolio


OUT = ROOT/"v338"


def choices(days, signals, omit=""):
    previous = {}
    overrides = {}
    for i, signal in signals.items():
        day = days[i]
        allowed = previous.get("mode") in ("dip", "jump") and previous["left"] == 0
        choice = "both" if allowed and day != omit else "wait"
        previous = schedule(previous, signal, choice)
        if previous["event"] == "jump":
            overrides[day] = choice
    return overrides


def review(row, tape, desk, marks, signals, omit):
    if row["arm"] != "roll":
        return audit.inspect(row, tape, desk, marks, signals)

    # Keep the V318 source hashes and original audit namespace intact.
    # Independently use the last active start and its due date, not the override list.
    def timing(s, i, arm, ready, active, ref, m):
        assert arm == "roll"
        allow = active is not None and i == ready and s["day"] != omit
        choice = "both" if allow else "wait"
        return audit.check_signal(s, i, choice, ready, active, ref, m)

    namespace = dict(audit.inspect.__globals__, check_signal=timing)
    check = FunctionType(audit.inspect.__code__, namespace)
    return check(row, tape, desk, marks, signals)


def simulate(desk, marks, signals, capital, policy, arm, omit=""):
    overrides = choices(desk.days, signals, omit) if arm == "roll" else None
    mode = "wait" if arm == "roll" else arm
    tape = replay(desk, marks, signals, capital, mode, policy, override=overrides)
    if overrides is not None:
        assert event_dates(tape, "jump") == list(overrides)
    if not tape[-1]["clear"]:
        raise ValueError((capital, policy.name, arm, omit, "未结清，不作结清比较"))
    row, years = metrics(desk, marks, (capital, policy.name, arm), tape, len(tape)-1)
    checked = review(row, tape, desk, marks, signals, omit)
    assert checked["final"] == row["final"]
    row.update(omit=omit, actions=checked["actions"], rollovers=checked["rollovers"],
               lost=checked["lost"], partial=checked["partial"], no_fill=checked["no_fill"])
    return row, years, tape


def match(row, original):
    for key, val in original.items():
        if isinstance(row[key], float):
            assert abs(row[key]-float(val)) < 1e-6, key
        else:
            assert str(row[key]) == val, key


def delta(row, before):
    return round(row["final"]-before["final"], 6)


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    markets, marks = materials(export=False)
    desk = Portfolio(markets["net"])
    signals = prepare(desk)
    original = {(int(r["cash"]), r["scenario"]): r for r in read("V331_continuous.csv")}
    paths = []
    annual = []
    comparisons = []
    decisions = []
    dropped = []
    assert len(original) == 16
    for cash in CAPITALS:
        for policy in PLAN:
            rows = {}
            books = {}
            for arm in ("both", "wait", "roll"):
                row, years, tape = simulate(desk, marks, signals, cash, policy, arm)
                rows[arm] = row
                books[arm] = tape
                paths.append(row)
                annual.extend(years)
            both = rows["both"]
            wait = rows["wait"]
            roll = rows["roll"]
            match(both, original[cash, policy.name])
            for tape in books.values():
                assert event_dates(tape, "dip") == event_dates(books["both"], "dip")
                assert [x["day"] for x in tape if x["event"] in ("jump", "skip")] == event_dates(books["both"], "jump")
            kept = books["roll"]
            missed = []
            for i, s in enumerate(kept):
                if s["event"] not in ("jump", "skip"):
                    continue
                yesterday = kept[i-1] if i else {}
                decisions.append(dict(cash=cash, scenario=policy.name, day=s["day"],
                                      prior=yesterday.get("mode", "cash"), blocked=int(yesterday.get("blocked", False)),
                                      original_prior=books["both"][i-1]["mode"] if i else "cash",
                                      event=s["event"], held=len(s["opening"]),
                                      retained=len(set(s["opening"]) & set(s["targets"])),
                                      buys=sum(o["filled"] for o in s["orders"].values() if o["side"] == 1)))
                if s["event"] != "jump" or policy.name not in ("base", "joint"):
                    continue
                omitted, _, other = simulate(desk, marks, signals, cash, policy, "roll", s["day"])
                paths.append(omitted)
                assert kept[:i] == other[:i] and other[i]["event"] == "skip"
                assert event_dates(other, "dip") == event_dates(kept, "dip")
                j = next(j for j in range(i, len(kept)) if kept[j]["clear"] and other[j]["clear"])
                missed.append(omitted["final"])
                dropped.append(dict(cash=cash, scenario=policy.name, day=s["day"],
                                    common=kept[j]["day"], edge_then=round(kept[j]["cash"]-other[j]["cash"], 6),
                                    edge_final=delta(roll, omitted), left=omitted["jumps"], final=omitted["final"],
                                    vs_both=delta(omitted, both), vs_wait=delta(omitted, wait), dd=omitted["dd"]))
            rival = max(both["final"], wait["final"])
            comparisons.append(dict(cash=cash, scenario=policy.name, final=roll["final"], dd=roll["dd"],
                                    vs_both=delta(roll, both), vs_wait=delta(roll, wait),
                                    dd_vs_both=round(roll["dd"]-both["dd"], 7),
                                    dd_vs_wait=round(roll["dd"]-wait["dd"], 7),
                                    fees_saved=round(both["fees"]-roll["fees"], 6),
                                    jumps=roll["jumps"], skip=roll["skip"], omitted=len(missed),
                                    min_edge=round(min(missed)-rival, 6) if missed else "",
                                    wins=sum(x > rival for x in missed)))
            print(cash, policy.name, len(paths), flush=True)
    for name, evidence in (("paths", paths), ("years", annual), ("compare", comparisons),
                           ("decisions", decisions), ("omit", dropped)):
        save(name, evidence, OUT)
    print(len(paths), "paths", sum(p["fills"] for p in paths), "fills")


if __name__ == "__main__":
    run()
