# -*- coding: utf-8 -*-
# python Stragety/Impulse/prices322.py  离线日线价格诊断，见V322.md。先完成V321。
# 比较两池前夜预选五股及合格股，从下一日开盘到第12或3个交易日后开盘。无交易入口。
import csv
from decimal import Decimal as D
from math import fsum
from math import prod
from statistics import mean
from statistics import median

from daily321 import FIRST
from daily321 import HERE
from daily321 import ROOT
from daily321 import save
from daily321 import source_inputs
from daily321 import verify
from picks321 import plans


OUT = ROOT / "v322"
HORIZON = {"dip": 12, "jump": 3}
SIDE = ("original", "combined")


def price(rows, period, flagged=False):
    if period[0] not in rows or period[-1] not in rows:
        return None, "open"
    first = rows[period[0]]
    last = rows[period[-1]]
    actions = []
    missing = 0
    previous = first
    alternate = D(str(first["close"])) / D(str(first["open"]))
    for day in period[1:]:
        if day not in rows:
            missing += 1
            continue
        current = rows[day]
        dividend = current["dividend"]
        if dividend and flagged:
            return None, "disputed"
        assert abs(previous["close"]-dividend-current["ref"]) < 1e-9
        if dividend:
            actions.append(previous["close"]/current["ref"])
        value = current["open"] if day == period[-1] else current["close"]
        alternate *= D(str(value))/(D(str(previous["close"]))-D(str(dividend)))
        previous = current
    ratio = last["open"]/first["open"]*prod(actions)
    assert abs(float(alternate)-ratio) < 1e-10
    return (ratio-1)*100, "interior" if missing else "ok"


def average(returns, codes):
    if any(returns[c] is None for c in codes):
        return None
    return fsum(returns[c] for c in codes)/len(codes)


def diff(original, combined, returns):
    old = average(returns, original)
    new = average(returns, combined)
    if old is None or new is None:
        return None
    assert len(set(original)) == len(set(combined)) == 5
    parts = (fsum(returns[c] for c in sorted(set(combined)-set(original)))
             - fsum(returns[c] for c in sorted(set(original)-set(combined)))) / 5
    assert abs(parts-(new-old)) < 1e-10
    return parts


def evaluate(inputs):
    calendar = inputs["calendar"]
    start = calendar.index(FIRST)
    with (HERE/"V321_picks.csv").open(encoding="utf8", newline="") as stream:
        frozen = {(r["day"], r["mode"]): r for r in csv.DictReader(stream)}
    assert len(frozen) == 198
    for i in range(start, len(calendar)):
        day = calendar[i]
        view = plans(inputs, i)
        for mode, length in HORIZON.items():
            saved = frozen.pop((day, mode))
            lists = view[0][mode]
            assert saved["asof"] == calendar[i-1] and saved["unknown"] == " ".join(view[2])
            assert all(saved[p] == " ".join(lists[p][:5]) and int(saved["n_"+p]) == len(lists[p]) for p in SIDE)
            complete = not view[2]
            assert complete == bool(int(saved["complete"]))
            period = calendar[i:i+length+1]
            ready = len(period) == length+1
            future = {}
            flags = {}
            for c in sorted(set(lists["original"]) | set(lists["combined"])):
                answer = price(inputs["book"][c], period, c in inputs["blocked"]) if ready else (None, "tail")
                future[c] = answer[0]
                flags[c] = answer[1]
            original = lists["original"][:5]
            combined = lists["combined"][:5]
            chosen = set(original) | set(combined)
            gap = diff(original, combined, future)
            row = dict(day=day, mode=mode, end=period[-1] if ready else "", offset=(i-start) % length,
                       complete=int(complete), unknown=saved["unknown"], common=saved["common"],
                       missing=" ".join(c for c in future if flags[c] == "open"),
                       disputed=" ".join(c for c in future if flags[c] == "disputed"),
                       interior=" ".join(c for c in future if flags[c] == "interior"),
                       no_price=" ".join(c for c in sorted(chosen) if ready and future[c] is None),
                       gap=gap)
            for p in SIDE:
                row[p] = average(future, lists[p][:5])
                control = average(future, lists[p])
                row[p+"_market"] = control
                row[p+"_edge"] = row[p]-control if control is not None and gap is not None else None
            yield row
    assert not frozen


def metrics(rows):
    for mode, horizon in HORIZON.items():
        cases = [r for r in rows if r["mode"] == mode]
        groups = {
            "complete": [r for r in cases if r["complete"]],
            "conditional": [r for r in cases if not r["complete"]],
            "all": cases,
        }
        for name, sample in groups.items():
            subdivisions = {"all": sample}
            for key in sorted({r["day"][:7] for r in sample}):
                subdivisions[key] = [r for r in sample if r["day"][:7] == key]
            for offset in range(horizon):
                subdivisions["phase"+str(offset)] = [r for r in sample if r["offset"] == offset]
            for part, data in subdivisions.items():
                for field in ("gap", "original_edge", "combined_edge"):
                    valid = [r for r in data if r[field] is not None]
                    if part.startswith("phase"):
                        assert all(a["end"] <= b["day"] for a, b in zip(valid, valid[1:]))
                    values = sorted(r[field] for r in valid)
                    n = len(valid)
                    first = "original" if field == "gap" else field[:-5]+"_market"
                    second = "combined" if field == "gap" else field[:-5]
                    yield dict(mode=mode, group=name, period=part, field=field, starts=len(data),
                               tail=sum(not r["end"] for r in data), pairs=n,
                               missing=sum(bool(r["end"]) and r[field] is None for r in data),
                               before=mean(r[first] for r in valid) if n else None,
                               after=mean(r[second] for r in valid) if n else None,
                               average=mean(values) if n else None, median=median(values) if n else None,
                               without_best=mean(values[:-1]) if n > 1 else None,
                               positive=sum(v > 1e-10 for v in values),
                               zero=sum(abs(v) <= 1e-10 for v in values),
                               negative=sum(v < -1e-10 for v in values))


def tidy(rows):
    return [{k: round(v, 8) if isinstance(v, float) else v for k, v in r.items()} for r in rows]


if __name__ == "__main__":
    inputs = source_inputs()
    verify(inputs)
    results = list(evaluate(inputs))
    assert len(results) == 198
    summary = list(metrics(results))
    save("pairs", tidy(results), OUT)
    save("summary", tidy(summary), OUT)
    print([(r["mode"], r["field"], r["pairs"], round(r["average"], 4))
           for r in summary if r["period"] == "all" and r["group"] == "complete"])
