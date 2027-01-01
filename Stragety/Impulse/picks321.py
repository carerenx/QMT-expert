# -*- coding: utf-8 -*-
# python Stragety/Impulse/picks321.py  日线候选诊断，见V321.md。没有交易入口。
# 原105及2020年合成105，前夜20日成交额中位≥1亿，昨收(3,90)，日变化绝对值<9.3%。
# 急跌按20日波动，急涨按较早10日累计变化，分别取前五。十点全池复核仍不可省。
from collections import Counter
from itertools import combinations
from math import exp
from math import fsum
from math import log
from math import prod
from math import sqrt
from statistics import median
from statistics import stdev

from daily321 import FIRST
from daily321 import save
from daily321 import source_inputs
from daily321 import verify


MODES = ("dip", "jump")


def calculate(book, dates, excluded):
    assert len(dates) == len(set(dates)) == 20 and dates == sorted(dates)
    result = {}
    missing = []
    for code, data in book.items():
        if code in excluded or not all(d in data and data[d]["ref"] for d in dates):
            missing.append(code)
            continue
        bars = [data[d] for d in dates]
        last = bars[-1]
        amount = median(r["amount"] for r in bars)
        if not (last["volume"] > 0 and 3 < last["close"] < 90 and
                abs(last["close"]/last["ref"]-1) < .093 and amount >= 1e8):
            continue
        ratios = [r["close"]/r["ref"] for r in bars]
        result[code] = dict(dip=stdev(log(x) for x in ratios), jump=prod(ratios[:10]),
                            amount=amount, close=last["close"])
    return result, missing


def ranks(members, scores, mode):
    return sorted((c for c in members if c in scores), key=lambda c: (-scores[c][mode], c))


def independent(book, dates, universe, excluded, mode):
    # Pairwise log differences yield sample variance. The jump score is monotone in log return.
    out = {}
    for code in universe:
        if code in excluded:
            continue
        bars = [book[code][d] for d in dates if d in book[code]]
        if len(bars) < 20 or any(r["ref"] is None for r in bars):
            continue
        turnover = sorted(x["amount"] for x in bars)
        last = bars[19]
        if turnover[9]+turnover[10] < 2e8 or last["volume"] <= 0:
            continue
        if last["close"] <= 3 or last["close"] >= 90:
            continue
        if abs(last["close"]-last["ref"]) >= .093*last["ref"]:
            continue
        logs = [log(r["close"])-log(r["ref"]) for r in bars]
        if mode == "dip":
            out[code] = sqrt(fsum((x-y)**2 for x, y in combinations(logs, 2))/380.)
        else:
            out[code] = exp(fsum(logs[:10]))
    return out


def plans(inputs, i, check=True):
    dates = inputs["calendar"][i-20:i]
    members = inputs["members"]
    # Disagreement list was only applied after the 12/09 observations had ended.
    excluded = inputs["blocked"] if dates[-1] >= "2026-12-09" else set()
    data = calculate(inputs["book"], dates, excluded)
    scores = data[0]
    missing = data[1]
    if check:
        truncated = {c: {d: r for d, r in records.items() if d <= dates[-1]}
                     for c, records in inputs["book"].items()}
        assert calculate(truncated, dates, excluded) == data
    result = {}
    for mode in MODES:
        if check:
            other = independent(inputs["book"], dates, inputs["book"], excluded, mode)
            assert set(scores) == set(other)
            assert all(abs(scores[c][mode]-other[c]) < 1e-10 for c in other)
        ranked = {}
        for pool, universe in members.items():
            ranked[pool] = ranks(universe, scores, mode)
            assert len(ranked[pool]) >= 10
            if check:
                order = sorted(set(universe) & set(other), key=lambda c: (-other[c], c))
                assert order[:10] == ranked[pool][:10], (dates[-1], pool, mode)
        result[mode] = ranked
    return result, scores, missing


def paired(inputs):
    calendar = inputs["calendar"]
    for i in range(calendar.index(FIRST), len(calendar)):
        analysis = plans(inputs, i)
        for mode, ranks_by_pool in analysis[0].items():
            old = ranks_by_pool["original"]
            new = ranks_by_pool["combined"]
            yield dict(day=calendar[i], asof=calendar[i-1], mode=mode,
                       complete=int(not analysis[2]), unknown=" ".join(analysis[2]),
                       n_original=len(old), n_combined=len(new), original=" ".join(old[:5]),
                       combined=" ".join(new[:5]), common=len(set(old[:5]) & set(new[:5])),
                       eligible_overlap=len(set(old) & set(new)))


def tally(rows, group, mode, members):
    old = set(members["original"])
    new = set(members["combined"])
    overlap = old & new
    distribution = Counter(r["common"] for r in rows)
    picks = {p: Counter(c for r in rows for c in r[p].split()) for p in members}
    for r in rows:
        # The common securities must occur in the same internal order on each side.
        sides = [[c for c in r[p].split() if c in overlap] for p in members]
        n = min(map(len, sides))
        assert n == r["common"] and sides[0][:n] == sides[1][:n]
    fields = dict(group=group, mode=mode, days=len(rows), same=sum(r["common"] for r in rows),
                  seats=5*len(rows), pct=round(sum(r["common"] for r in rows)*20/len(rows), 6))
    fields.update({"days_"+str(n): distribution[n] for n in range(6)})
    for pool, counts in picks.items():
        code = sorted(counts, key=lambda c: (-counts[c], c))[0]
        fields[pool+"_distinct"] = len(counts)
        fields[pool+"_exclusive"] = sum(n for c, n in counts.items() if c not in overlap)
        fields[pool+"_most"] = code
        fields[pool+"_count"] = counts[code]
        longest = 0
        previous = {}
        consecutive = {}
        for row in rows:
            if previous.get("day") != row["asof"]:
                consecutive = {}
            consecutive = {c: consecutive.get(c, 0)+1 for c in row[pool].split()}
            longest = max(longest, max(consecutive.values()))
            previous = row
        fields[pool+"_run"] = longest
    return fields


def report(inputs, rows):
    months = sorted({r["day"][:7] for r in rows})
    for mode in MODES:
        scope = [r for r in rows if r["mode"] == mode]
        for name in ["complete", "conditional", "all"]+months:
            sample = [r for r in scope if name == "all" or name == r["day"][:7] or
                      name == ("complete" if r["complete"] else "conditional")]
            if sample:
                yield tally(sample, name, mode, inputs["members"])


def next_watch(inputs):
    days = inputs["calendar"]
    view = plans(inputs, len(days))
    for mode in MODES:
        for pool, names in view[0][mode].items():
            missed = sorted(set(view[2]) & set(inputs["members"][pool]))
            for n, code in enumerate(names[:10], 1):
                r = view[1][code]
                yield dict(asof=days[-1], pool=pool, mode=mode, rank=n, code=code,
                           status="review" if n <= 5 else "reserve",
                           score=round(r[mode], 10), prior_close=r["close"],
                           median_amount=round(r["amount"], 2), omitted=" ".join(missed))


if __name__ == "__main__":
    inputs = source_inputs()
    verify(inputs)
    rows = list(paired(inputs))
    assert len(rows) == 198
    groups = list(report(inputs, rows))
    save("picks", rows)
    save("overlap", groups)
    save("watch", list(next_watch(inputs)))
    print("paired", len(rows), "complete", sum(r["complete"] for r in rows))
    print([(r["group"], r["mode"], r["days"], r["same"]) for r in groups if r["group"] in ("complete", "all")])
