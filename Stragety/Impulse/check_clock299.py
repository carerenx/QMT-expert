# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_clock299.py。见V299.md。只读12月31日及此前资料，检查1月4日原计时。
# 全部未决0至11开始，510300日内范围只排除不可能的新轮。无分钟回测、委托、账户或历史回填。
import csv
from fractions import Fraction
import json
import math

import check_close298 as audit
from check_preopen255 import digest, encode
from close_chain import read
from observation_core import require
from paired_core import parse_pair
from prior_clock290 import starting_states
from watch298 import PLAN, frozen

FULL = frozenset(range(12))
EPSILON = Fraction(1, 10**12)
OUT = audit.OUT.parent/"v299"


def number(value):
    value = Fraction(str(value))
    require(value > 0, "nonpositive price")
    return value


def possible(history, i, low, high):
    require(len(history) == 20 and 9 <= i <= 19, "bad warmup")
    base = number(history[i][1])
    bottom = number(low)/base
    top = number(high)/base
    close = number(history[i][0])/base
    require(Fraction(88, 100) < bottom <= close <= top < Fraction(112, 100), "inconsistent range")
    changes = [number(row[0])/number(row[1]) for row in history[i-9:i]]
    long_leg = math.prod(changes)
    short_leg = math.prod(changes[-2:])
    dip = Fraction(96, 100)
    jump = Fraction(1025, 1000)
    choices = {0}
    if bottom*long_leg <= dip+EPSILON:
        choices.add(11)
    if top*long_leg >= dip-EPSILON and top*short_leg >= jump-EPSILON:
        choices.add(2)
    return frozenset(choices)


def forward(allowed, start=FULL):
    left = set(start)
    for group in allowed:
        require(0 in group and set(group) <= {0, 2, 11}, "invalid direction set")
        left = {v-1 if v else next_left for v in left for next_left in group}
    return frozenset(left)


def direct(allowed):
    require(len(allowed) == 11, "need eleven days")
    result = {0}
    for lag, group in enumerate(reversed(allowed)):
        for v in group:
            if v > lag:
                result.add(v-lag)
    return frozenset(result)


def states(values):
    return " ".join(str(i) for i in sorted(values))


def table(dates, history, ranges):
    require(len(set(dates)) == len(dates) == len(history) == 20 and sorted(dates) == dates and
            dates[0] >= "2020-01-01" and dates[-1] < audit.NEXT, "calendar integrity")
    require([r[0] for r in ranges] == dates[-11:], "unknown dates")
    groups = [possible(history, i, row[1], row[2]) for i, row in enumerate(ranges, 9)]
    result = forward(groups)
    previous = starting_states(dates, history, "daily", ranges)
    require(result == direct(groups) == previous, "calendar implementations disagree")
    rows = []
    for j, group in enumerate(groups):
        test = list(groups)
        test[j] = {0, 2, 11}
        less = forward(test)
        require(result <= less and direct(test) == less, "relaxation lost eligible state")
        rows.append(dict(day=ranges[j][0], possible_dip=int(11 in group), possible_jump=int(2 in group),
                         still_possible=states({v-(10-j) for v in group if v > 10-j}),
                         after=states(forward(groups[:j+1])), final=states(result),
                         missing_one_range=states(less), additional=states(less-result)))
    return rows


def tighten(history, last, paired, report):
    require(last[0] == audit.c.DAY and report["orders_allowed"] is False and
            report["hold_state"] == "unknown", "only sealed December 31 observations")
    ref = number(history[-1][1])
    require(len(paired) == 4 and number(paired[0]) == ref and number(paired[1]) > 0, "fund mismatch")
    ratios = [number(row[0])/number(row[1]) for row in history[:-1]]
    accepted = []
    for value, rec in zip(paired[2:], (report, report["five"]), strict=True):
        price = number(value)
        require(number(last[1]) <= price <= number(last[2]), "outside daily range")
        long = math.prod(ratios[-9:])*price/ref
        short = math.prod(ratios[-2:])*price/ref
        require(abs(long-Fraction(96, 100)) > EPSILON and abs(short-Fraction(1025, 1000)) > EPSILON,
                "ambiguous trigger")
        mode = "dip" if long < Fraction(96, 100) else "jump" if short > Fraction(1025, 1000) else "cash"
        require(mode == rec["conditional"] and rec["qualified"] >= 5, "conditional observation conflict")
        accepted.append(mode)
    require(accepted[0] == accepted[1], "two sources disagree")
    return {0} | {dict(cash=0, dip=11, jump=2)[accepted[0]]}


def combined(rows, history, ranges, verified):
    groups = [possible(history, i, row[1], row[2]) for i, row in enumerate(ranges, 9)]
    require(set(verified) <= groups[-1] and 0 in verified, "unsupported reduction")
    daily = groups.copy()
    groups[-1] = verified
    result = forward(groups)
    require(result == direct(groups), "reduced states differ")
    for j, row in enumerate(rows):
        # If the final range were unavailable we also drop that day's validated price.
        relaxed = list(groups)
        relaxed[j] = {0, 2, 11}
        row["with_paired"] = states(result)
        row["without_one_day"] = states(forward(relaxed))
    return [dict(initial=k, before_last=states(forward(groups[:-1], {k})),
                 after_daily=states(forward(daily, {k})),
                 after_paired=states(forward(groups, {k}))) for k in sorted(FULL)]


def source():
    plan = json.loads(frozen(audit.OUT/"plan.json", PLAN))
    require(plan["day"] == audit.NEXT and plan["hold_state"] == "unknown" and
            plan["orders_allowed"] is False, "scope mismatch")
    cfg = audit.c.inputs()
    snapshot = audit.windows(*cfg)[0]
    prior = audit.roll(cfg[0], snapshot, audit.c.model())[3]
    require(digest(encode(prior)) == plan["prior_digest"], "20-day history changed")
    dates = prior["dates"]
    j = prior["codes"].index("510300")
    history = [(s[j], r[j]) for s, r in zip(prior["close"], prior["reference"], strict=True)]
    primary = read(snapshot["close"], "510300", "daily")[-21:]
    other = read(snapshot["close"], "510300", "cross")[-21:]
    require(len(primary) == len(other) == 21 and dates == [x[0] for x in primary[1:]], "dates")
    for i, row in enumerate(primary):
        require(len(row) == 6 and row[0] == other[i]["day"], "unknown fund action")
        require(all(number(row[k]) == number(other[i][field])
                    for k, field in enumerate(("open", "close", "high", "low"), 1)), "daily mismatch")
        require(number(row[5]) > 0 and number(other[i]["volume"]) > 0, "missing volume")
        if i:
            require(number(row[2]) == number(history[i-1][0]) and
                    number(primary[i-1][2]) == number(history[i-1][1]), "reference discontinuity")
    ranges = [(x[0], float(x[4]), float(x[3])) for x in primary[-11:]]
    rows = table(dates, history, ranges)
    folder = audit.c.folder("morning")
    paired = parse_pair("510300", audit.c.DAY, audit.c.read(folder/"510300_minute.json"),
                        audit.c.read(folder/"510300_five.json"))
    morning = snapshot["morning"]
    require(number(paired[2]) == number(morning[0]["510300"]["close"]) and
            number(paired[1]) == number(morning[0]["510300"]["volume"]), "sealed minute changed")
    exact = tighten(history, ranges[-1], paired, morning[1])
    branches = combined(rows, history, ranges, exact)
    require(audit.windows(*audit.c.inputs())[1]["morning"] == morning[1], "different closing proof")
    inputs = [dict(day=day, close=history[i][0], reference=history[i][1],
                   low=ranges[i-9][1] if i >= 9 else "", high=ranges[i-9][2] if i >= 9 else "",
                   ten_minute=paired[2] if i == 19 else "", ten_five=paired[3] if i == 19 else "")
              for i, day in enumerate(dates)]
    return rows, branches, inputs


def run():
    require(__debug__, "assertions required")
    results = source()
    OUT.mkdir(exist_ok=True)
    for name, rows in zip(("clock", "branches", "inputs"), results, strict=True):
        with (OUT/(name+".csv")).open("w", encoding="utf8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    latest = results[0][-1]
    print("conditional only", audit.NEXT, "daily", latest["final"], "with pair", latest["with_paired"],
          "unknown holdings, no orders")


if __name__ == "__main__":
    run()
