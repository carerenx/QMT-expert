# -*- coding: utf-8 -*-
# python Stragety/Impulse/confirm328.py  原105股票日线范围检查，见V328.md。无交易。
# 按V312条件时钟对每个必要日期做反例，按价格分位枚举原双向排名的可行前五。
from collections import defaultdict
from zipfile import ZipFile

import daily321 as d
from events325 import confirmed
from events325 import stop_view
from frontier328 import OUT
from frontier328 import front
from frontier328 import list_count
from frontier328 import ordered
from frontier328 import score
from gap320 import native
import pulse326 as p


def projected(days, pattern, initial, stop):
    left = initial
    found = []
    for day in days:
        mode = pattern[day]
        if not left and mode != "cash":
            left = p.HOLD[mode]-1
            found.append(day+"_"+mode)
            if stop:
                break
        else:
            left = max(0, left-1)
    return tuple(found)


def prove(book, period, first):
    dates = [day for day in book if period[1] <= day <= period[2]]
    seed = p.warm(book, dates[0], native())
    nominal = {day: book[day]["nominal"] for day in dates}
    uncertain = {day: book[day]["bounds"].split() for day in dates if " " in book[day]["bounds"]}
    assert min(dates.index(d) for d in uncertain) >= max(seed)
    assert all(nominal[d] == "cash" for d in dates[:max(seed)])
    target = projected(dates, nominal, 0, first)
    assert all(projected(dates, nominal, x, first) == target for x in seed)
    label = "first" if first else "continuous"
    necessary = {}
    for day, options in uncertain.items():
        for alternative in options:
            changed = projected(dates, {**nominal, day: alternative}, 0, first)
            if changed != target:
                necessary[day] = (alternative, changed)
    # Group all compatible histories by remaining counter and by their entire entry sequence.
    states = {(0, ()): 1}
    fixed = {(0, ()): 1}
    for day in dates:
        options = book[day]["bounds"].split()
        assert nominal[day] in options
        states = advance(states, options, day, first)
        fixed = advance(fixed, [nominal[day]] if day in necessary else options, day, first)
    assert {key[1] for key in fixed} == {target}
    outcomes = {key[1] for key in states}
    assert target in outcomes
    total = sum(states.values())
    assert total == 2**len(uncertain)
    assert sum(fixed.values()) == 2**(len(uncertain)-len(necessary))
    summary = dict(period=period[0], scope=label, combinations=total, paths=len(outcomes),
                   nominal=" ".join(target), necessary=len(necessary), unresolved=sum(fixed.values()),
                   names=" ".join(necessary))
    proof = [dict(period=period[0], scope=label, day=k, nominal=nominal[k], alternative=v[0],
                  path=" ".join(v[1])) for k, v in necessary.items()]
    return summary, proof, sorted({a[0] for a in outcomes})


def advance(states, options, day, first):
    after = defaultdict(int)
    for (left, trace), count in states.items():
        for mode in options:
            active = not left and mode in p.HOLD and not (first and trace)
            clock = p.HOLD[mode]-1 if active else max(0, left-1)
            path = trace+(day+"_"+mode,) if active else trace
            after[clock, path] += count
    return dict(after)


def diagnostic(date, mode, first, inputs, highs):
    index = inputs["calendar"].index(date)
    dates = inputs["calendar"][index-20:index]
    names = inputs["members"]["original"]
    history = {}
    today = {}
    for c in names:
        stock = inputs["book"][c]
        history[c] = [(stock[x]["close"], stock[x]["ref"], stock[x]["amount"], stock[x]["volume"])
                      for x in dates]
        raw = highs[c][date]
        today[c] = (int(raw["low"])/100, int(raw["high"])/100, stock[date]["ref"], stock[date]["volume"])
    result = score(names, history, today)
    order = ordered(result, mode)
    flags = {c: row["status"] for c, row in result.items()}
    for removals in (0, 1):
        count = list_count(order, flags, removals)
        possible = front(order, flags, removals)
        assert count == len(possible)
        seen = set().union(*possible)
        constant = set.intersection(*(set(t) for t in possible))
        row = dict(day=date, mode=mode, first=int(first), skip=removals,
                   n=count, must=" ".join(c for c in order if c in constant),
                   width=len(seen), possible=" ".join(c for c in order if c in seen),
                   flexible=" ".join(c for c in order if c in seen and flags[c] == "may"))
        for key in ("strict", "wide"):
            ahead = tuple(c for c in order if result[c][key])[:5]
            hits = [len(set(t)&set(ahead)) for t in possible]
            row[key] = " ".join(ahead)
            row[key+"_exact_possible"] = int(ahead in possible)
            row[key+"_min"] = min(hits)
            row[key+"_max"] = max(hits)
        yield row


def main():
    book = p.history()
    p.compare_inputs(book)
    p.classify(book)
    summary = []
    cases = []
    firsts = set()
    selected = set()
    for period in p.PERIODS:
        for first in (True, False):
            result = prove(book, period, first)
            summary.append(result[0])
            cases.extend(result[1])
            firsts.update(result[2])
            selected.update(result[0]["nominal"].split())
    baseline = d.source_inputs()
    d.verify(baseline)
    inputs = stop_view(baseline, confirmed(baseline)[0], True)
    with ZipFile(d.DAY) as z:
        highs = {c: d.official(z, c) for c in inputs["members"]["original"]}
    records = []
    for label in sorted(firsts | selected):
        date = label[:10]
        mode = label[11:]
        records.extend(diagnostic(date, mode, label in firsts, inputs, highs))
    d.save("proof", cases, OUT)
    d.save("paths", summary, OUT)
    d.save("pools", records, OUT)
    print("firsts", sorted(firsts), "sample rows", len(records))


if __name__ == "__main__":
    main()
