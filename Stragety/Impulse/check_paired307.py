# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_paired307.py。先执行paired_pool307.py，见V307.md。
# 对照逐日配对。缺组保留，不补成交。另用相同分钟的收盘价估值，不作为可成交结果。
from collections import Counter
import csv
from statistics import mean, median

from paired_pool307 import OUT, confirm, markets, quote, read, ring, rounded, write


def table(name):
    with (OUT/(name+".csv")).open(encoding="utf8") as handle:
        return list(csv.DictReader(handle))


def leg(m, i, end, j):
    first = m.bars[i, 41, j]
    last = m.bars[end, 40, j]
    assert first[3] > 0 and last[3] > 0
    units = 1.
    dividends = 0.
    for k in range(i+1, end+1):
        dividends += units*float(m.div[k, j])
        units *= float(m.split[k, j])
    return (units*float(last[3])+dividends)/float(first[3])-1


def valuation(m, i, end, j, dip, refill):
    points = [(i, 41), (end, 40)]
    move = leg(m, i, end, j)
    if dip:
        move /= 2
        if refill:
            move += leg(m, i+3, end, j)/2
            points.append((i+3, 41))
    rows = [quote(m.bars[k, minute, j], m.reference[k, j]) for k, minute in points]
    return (move*100, sum(not q["volume"] for q in rows), sum(q["outside"] for q in rows))


def estimate(m, days, index, plan):
    i = days.index(plan["start"])
    dip = plan["mode"] == "dip"
    end = i+(12 if dip else 3)
    refill = dip and confirm(m, i+3)
    names = plan["ranking"].split()
    values = [valuation(m, i, end, index[c], dip, refill) for c in names]
    etf = valuation(m, i, end, index["510300"], dip, refill)
    assert abs(etf[0]-float(plan["etf"])) < 1e-7
    return dict(val_top=mean(x[0] for x in values[:5]), val_next=mean(x[0] for x in values[5:10]),
                val_pool=mean(x[0] for x in values), zero=sum(x[1] for x in values),
                outside=sum(x[2] for x in values), fund_zero=etf[1], fund_outside=etf[2])


def combine(plan, actual, missing, vectors):
    day = plan["start"]
    names = plan["ranking"].split()
    assert len(names) == int(plan["eligible"]) == len(set(names))
    parts = []
    for group in ("top", "next", "ring0", "ring1"):
        if group.startswith("ring"):
            baskets = ring(names, day, int(group[-1]))
            assert Counter(c for group_names in baskets for c in group_names) == dict.fromkeys(names, 5)
        else:
            baskets = [names[:5] if group == "top" else names[5:10]]
        path = []
        for i, basket in enumerate(baskets):
            key = (day, group, str(i))
            assert (key in actual) != (key in missing)
            if key in actual:
                r = actual.pop(key)
                path.append(float(r["pct"]))
                assert abs(float(r["profit"])/500-path[-1]) < 1e-7
            else:
                r = missing.pop(key)
                path.append(None)
            assert r["mode"] == plan["mode"] and basket == r["names"].split()
        parts.append(path)
        vectors.append(dict(start=day, group=group, n=len(path), missing=path.count(None),
                            pct=" ".join(str(x) if x is not None else "NA" for x in path)))
    top = parts[0][0]
    assert top is not None
    alt = [[x for x in seq if x is not None] for seq in parts[2:]]
    ref = alt[0]+alt[1]
    averages = [mean(xs) for xs in alt]
    complete = int(len(ref) == 2*len(names))
    return dict(eligible=len(names), top=top, next=parts[1][0], etf=float(plan["etf"]),
                n_0=len(alt[0]), n_1=len(alt[1]), mean_0=averages[0], mean_1=averages[1],
                complete=complete, available=mean(averages), pool=mean(averages) if complete else None,
                below=sum(v < top for v in ref), percentile=100*sum(v < top for v in ref)/len(ref))


def stats(block, sample, mode, year, left, right):
    chosen = [r for r in block if r[left] is not None and r[right] is not None]
    if not chosen:
        return []
    diffs = {r["start"]: r[left]-r[right] for r in chosen}
    assert len(diffs) == len(chosen)
    values = sorted(diffs.values())
    return [rounded(dict(sample=sample, mode=mode, year=year, left=left, right=right, n=len(values),
                         wins=sum(x > 0 for x in values), left_mean=mean(r[left] for r in chosen),
                         right_mean=mean(r[right] for r in chosen), diff=mean(values), median=median(values),
                         trim3=mean(values[:-3]) if len(values) > 3 else "",
                         minimum=min(values), worst=min(diffs, key=diffs.get),
                         maximum=max(values), best=max(diffs, key=diffs.get)))]


def summarize(rows):
    results = []
    for sample in ("qualified", "all"):
        part = [r for r in rows if r["qualified"] or sample == "all"]
        for mode in ("both", "dip", "jump"):
            sides = [r for r in part if mode == "both" or r["mode"] == mode]
            for year in ["total"]+sorted({x["start"][:4] for x in sides}):
                group = [r for r in sides if year == "total" or r["start"].startswith(year)]
                full = [r for r in group if r["complete"]]
                for right in ("next", "pool", "etf", "available"):
                    results.extend(stats(group, sample, mode, year, "top", right))
                results.extend(stats(group, sample, mode, year, "pool", "etf"))
                results.extend(stats(group, sample, mode, year, "val_top", "val_pool"))
                if year == "total":
                    for left, right in (("top", "etf"), ("top", "mean_0"), ("top", "mean_1"),
                                        ("val_top", "val_pool"), ("val_pool", "etf")):
                        results.extend(stats(full, sample+"_complete", mode, year, left, right))
                    for left, right in (("val_top", "val_next"), ("val_pool", "etf"), ("val_top", "etf")):
                        results.extend(stats(group, sample, mode, year, left, right))
    return results


def mapping(rows):
    result = {(x["start"], x["group"], x["slot"]): x for x in rows}
    assert len(result) == len(rows)
    return result


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    m = markets()[0]
    days = m.days.strftime("%Y%m%d").tolist()
    index = {c: j for j, c in enumerate(m.codes)}
    actual = mapping(table("paths"))
    missing = mapping(table("incomplete"))
    origin = {x["start"]: x for x in read("V306_rounds.csv")}
    vectors = []
    rows = []
    for p in table("plans"):
        day = p["start"]
        before = origin.pop(day)
        row = dict(start=day, mode=p["mode"], qualified=int(before["qualified"]))
        row.update(combine(p, actual, missing, vectors))
        assert row["top"] == float(before["pct"]) and row["mode"] == before["mode"]
        row.update(estimate(m, days, index, p))
        rows.append(rounded(row))
    assert not actual and not missing and not origin
    write("vectors", vectors)
    write("paired", rows)
    write("summary", summarize(rows))
    print("verified", len(rows), len(vectors), "complete", sum(r["complete"] for r in rows))


if __name__ == "__main__":
    run()
