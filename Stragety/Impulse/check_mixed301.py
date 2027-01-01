# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_mixed301.py。V301.md。离线核实原105股启动前11个交易日中哪些需要十点价。
# 急跌12日优先，急涨3日。缺少分钟只保留当日日范围，逐个撤日核对首轮。不询价、不交易。
import csv
import json
import math
from zipfile import ZipFile

from check_clock299 import EPSILON, number, possible, direct, forward, states
from check_native291 import fund_frame, markets, model, read
from main_data import ROOT
from paper_clock289 import ETF, advance, common, inspect
from prior_clock290 import starting_states

OUT = ROOT/"v301"
NAMES = ("daily", "last", "two", "relevant", "full")
ALL = frozenset(range(11))


def active(groups):
    if len(groups) != 11:
        raise ValueError("need 11 daily constraints")
    return frozenset(i for i, group in enumerate(groups) if max(group) > 10-i)


def combine(coarse, precise, keep):
    if len(coarse) != 11 or len(precise) != 11 or not keep <= ALL:
        raise ValueError("invalid subset")
    if not all(0 in y and y <= x for x, y in zip(coarse, precise)):
        raise ValueError("contradiction")
    result = [precise[i] if i in keep else coarse[i] for i in range(11)]
    before = direct(result)
    assert before == forward(result)
    return before


def paths(timeline, start, seed):
    hits = []
    left = seed
    for k in range(start, len(timeline)):
        row = timeline[k]
        if common(left, row["potential"]):
            assert row["fresh"]
            hits.append(row["day"])
        left = advance(left, row["potential"])
        assert row["left"] in left
    return tuple(hits)


def intraday(prices, i, bound, point):
    if not (point[0] == bound[0] and bound[1] <= point[1] == point[2] <= bound[2]):
        raise ValueError("ten outside range")
    ratio = number(point[1])/number(prices[i][1])
    legs = [number(c)/number(r) for c, r, *_ in prices[i-9:i]]
    long = math.prod(legs)*ratio
    short = math.prod(legs[-2:])*ratio
    groups = {0}
    if long <= number("0.96")+EPSILON:
        groups.add(11)
    if long >= number("0.96")-EPSILON and short >= number("1.025")-EPSILON:
        groups.add(2)
    return frozenset(groups)


def verify(timeline, start, case, prices, day_ranges, exact):
    coarse = [possible(prices, j+9, bound[1], bound[2]) for j, bound in enumerate(day_ranges)]
    fine = [intraday(prices, j+9, day_ranges[j], tick) for j, tick in enumerate(exact)]
    needed = active(coarse)
    days = [x[0] for x in day_ranges]
    sets = [frozenset(), {10}, {9, 10}, needed, ALL]
    value = dict(start=case["start"], paper=case["paper"], prior=case["prior_left"],
                 relevant_days=len(needed), dates=" ".join(days[i] for i in sorted(needed)))
    prior = int(case["prior_left"])
    assert timeline[start]["day"] == case["start"]
    assert prior == (timeline[start-1]["left"] if start else 0)
    cache = {}

    def evaluate(keep):
        seed = combine(coarse, fine, keep)
        assert prior in seed
        if seed not in cache:
            cache[seed] = paths(timeline, start, seed)
        return seed, cache[seed]

    output = {}
    for label, keep in zip(NAMES, sets, strict=True):
        test = evaluate(keep)
        output[label] = test
        value[label+"_states"] = states(test[0])
        value[label+"_first"] = next(iter(test[1]), "")
        value[label+"_hits"] = len(test[1])
    assert output["relevant"] == output["full"]
    for label, old in (("daily", "daily"), ("full", "ten")):
        for k in ("states", "first", "hits"):
            assert str(value[label+"_"+k]) == case[old+"_"+k]
    base = output["daily"]
    full = output["full"]
    assert base[0] >= output["last"][0] >= output["two"][0] >= full[0]
    assert set(base[1]) <= set(output["last"][1]) <= set(output["two"][1]) <= set(full[1])
    success = []
    delayed = []
    changed = []
    single = []
    for i in sorted(ALL):
        reduced = evaluate(ALL-{i})
        assert full[0] <= reduced[0] <= base[0]
        assert set(base[1]) <= set(reduced[1]) <= set(full[1])
        if reduced != full:
            assert i in needed
            changed.append(days[i])
        first = next(iter(reduced[1]), "")
        if first and first == case["paper"]:
            success.append(days[i])
        if first != value["full_first"]:
            delayed.append(days[i])
        single.append(dict(lag=11-i, changed=int(reduced != full), first_changed=int(first != value["full_first"]),
                           confirmed=int(bool(first) and first == case["paper"])))
    value.update(changed_without=" ".join(changed), later_without=" ".join(delayed),
                 confirmed_if_missing=len(success))
    return value, single


def inputs():
    q = model()
    material = markets()
    tape = material[1]
    frame = fund_frame(*material)
    dates = material[0].days.strftime("%Y%m%d").tolist()
    assert dates[0] >= "20200101" and len(frame) == len(dates)*241
    # One real V291 reduction for each session. Only previous completed days enter a seed.
    summary = {}
    for i, d in enumerate(dates):
        bars = frame.iloc[i*241:(i+1)*241]
        info = q.reduce_prior(bars, [d])
        assert info["status"] == "ok", d
        tick = info["rows"][0]
        assert tick["day"] == d and tick["count"] == 241
        assert tick["ten"] == tape[i, 30, 3] and tick["close"] == tape[i, -1, 3]
        summary[d] = tick
    with ZipFile(ROOT/"v289"/"historical_only.zip") as z:
        filenames = sorted(z.namelist())
        timeline = list(inspect((p, z.read(p)) for p in filenames))
        old = read("V290_starts.csv")
        assert len(timeline) == len(old) == 1105
        out = []
        stressed = []
        for start, case in enumerate(old):
            state = json.loads(z.read(filenames[start]))
            offset = dates.index(case["start"])
            past = dates[offset-20:offset]
            assert past == state["dates"] and state["day"] == case["start"]
            assert state["snapshot"][ETF]["close"] == summary[state["day"]]["ten"]
            prices = state["prior"][ETF]
            assert [x[0] for x in prices] == [summary[d]["close"] for d in past]
            recent = past[-11:]
            day_ranges = [(d, summary[d]["low"], summary[d]["high"]) for d in recent]
            exact = [(d, summary[d]["ten"], summary[d]["ten"]) for d in recent]
            assert states(starting_states(past, prices, "daily", day_ranges)) == case["daily_states"]
            assert states(starting_states(past, prices, "ten", exact)) == case["ten_states"]
            result = verify(timeline, start, case, prices, day_ranges, exact)
            out.append(result[0])
            stressed.extend(result[1])
    return out, stressed


def save(name, rows):
    with (OUT/(name+".csv")).open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def aggregate(rows, scope):
    data = dict(scope=scope, starts=len(rows), with_paper=sum(bool(r["paper"]) for r in rows),
                total_days=sum(r["relevant_days"] for r in rows),
                no_day=sum(not r["relevant_days"] for r in rows),
                one_day=sum(r["relevant_days"] == 1 for r in rows))
    for name in NAMES:
        hits = [r for r in rows if r["paper"] and r[name+"_first"] == r["paper"]]
        data[name+"_confirmed"] = len(hits)
        data[name+"_dates"] = len(set(r["paper"] for r in hits))
        data[name+"_same_seed"] = sum(r[name+"_states"] == r["full_states"] for r in rows)
        data[name+"_first_improved"] = sum(bool(r[name+"_first"]) and
                                           (not r["daily_first"] or r[name+"_first"] < r["daily_first"])
                                           for r in rows)
    return data


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    result = inputs()
    rows = result[0]
    loss = result[1]
    dates = sorted(set(r["start"][:4] for r in rows))
    total = aggregate(rows, "all")
    summary = [total]+[aggregate([r for r in rows if r["start"].startswith(y)], y) for y in dates]
    gaps = []
    for lag in range(1, 12):
        cohort = [s for s in loss if s["lag"] == lag]
        assert len(cohort) == len(rows)
        gaps.append(dict(lag=lag, starts=len(cohort), daily_confirmed=total["daily_confirmed"],
                         mixed_confirmed=sum(c["confirmed"] for c in cohort),
                         changed_states=sum(c["changed"] for c in cohort),
                         first_changed=sum(c["first_changed"] for c in cohort)))
    assert sum(g["mixed_confirmed"] for g in gaps) == sum(r["confirmed_if_missing"] for r in rows)
    OUT.mkdir(exist_ok=True)
    save("starts", rows)
    save("summary", summary)
    save("gaps", gaps)
    print(total)
    print("left out one session", sum(g["mixed_confirmed"] for g in gaps), "of", len(loss))


if __name__ == "__main__":
    run()
