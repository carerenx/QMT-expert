# -*- coding: utf-8 -*-
# python Stragety/Impulse/prior324.py  只读V318分钟包，见V324.md。不交易。
# 只比较前夜有无昨日9.3%限制。十点按V312全量原条件选股，不计持有期，不合成收益。
import csv
from math import log
from math import prod
from statistics import median
from statistics import stdev
from zipfile import ZipFile

import numpy as np

from daily321 import ROOT
from daily321 import save
from gap320 import native
import inputs318 as packed


OUT = ROOT/"v324"


def prices():
    if not __debug__:
        raise RuntimeError("需要数据断言")
    with packed.INDEX.open(encoding="utf8", newline="") as stream:
        manifest = list(csv.DictReader(stream))
    daily = {}
    early = {}
    with ZipFile(packed.PACK) as z:
        packed.verify_index(z, manifest)
        dates = packed.checked(z, manifest[0]).decode("ascii").splitlines()
        assert dates == sorted(set(dates)) and len(dates) == packed.COUNT
        assert dates[0] == "20200901" and dates[-1] == "20260806"
        for item in manifest[1:]:
            code = item["filename"][:6]
            array = np.frombuffer(packed.checked(z, item), dtype="<f8").reshape(packed.COUNT, packed.WIDTH)
            bars = packed.validate(code, array)
            refs = array[:, -3].tolist()
            daily[code] = list(zip(bars[:, -1, 3].tolist(), refs, bars[:, :, 5].sum(axis=1).tolist(),
                                   bars[:, :, 4].sum(axis=1).tolist(), strict=True))
            early[code] = [dict(close=float(a[3]), volume=float(a[4]), ref=b)
                           for a, b in zip(bars[:, 30], refs, strict=True)]
    return dates, daily, early


def screens(codes, history, quotes):
    strict = set()
    wide = set()
    ten = set()
    scores = {"dip": {}, "jump": {}}
    for code in codes:
        bars = history[code]
        if median(a[2] for a in bars) < 1e8:
            continue
        last = bars[-1]
        ratios = [a[0]/a[1] for a in bars]
        if 3 < last[0] < 90 and last[3] > 0:
            wide.add(code)
            if abs(ratios[-1]-1) < .093:
                strict.add(code)
        q = quotes[code]
        if 3 < q["close"] < 90 and q["volume"] > 0 and abs(q["close"]/q["ref"]-1) < .093:
            ten.add(code)
        scores["dip"][code] = stdev(log(x) for x in ratios)
        scores["jump"][code] = prod(ratios[:10])
    return strict, wide, ten, scores


def comparison(groups, mode, omit):
    scores = groups[3][mode]
    ordered = sorted((c for c in scores if c != omit), key=lambda c: (-scores[c], c))
    targets = [[c for c in ordered if c in g][:5] for g in groups[:3]]
    assert all(len(l) == 5 for l in targets)
    full = targets[2]
    removed = groups[1]-groups[0]-{omit}
    again = removed & groups[2]
    row = dict(removed=len(removed), back=len(again), back_targets=" ".join(c for c in full if c in again),
               ten=" ".join(full))
    for j, label in enumerate(("strict", "wide")):
        row[label] = " ".join(targets[j])
        row[label+"_hit"] = len(set(targets[j]) & set(full))
        row[label+"_exact"] = int(targets[j] == full)
    return row


def evaluate(dates, daily, early):
    q = native()
    codes = list(q.STOCKS)
    assert set(codes) | {q.ETF} == set(daily) == set(early)
    for i in range(20, len(dates)):
        history = {c: daily[c][i-20:i] for c in daily}
        quotes = {c: early[c][i] for c in daily}
        result = q.new_day(None, dates[i], dates[i-20:i], history, quotes, {})
        groups = screens(codes, history, quotes)
        assert result["eligible"] == len(groups[2])
        direction = result["mode"]
        for mode in ("dip", "jump"):
            for omit in ("", "600584"):
                trial = comparison(groups, mode, omit)
                if not omit and direction == mode:
                    assert trial["ten"].split() == result["targets"]
                yield dict(day=dates[i], mode=mode, triggered=int(direction == mode), omit=omit, **trial)


def counts(rows):
    n = len(rows)
    def column(name):
        return sum(r[name] for r in rows)
    return dict(days=n, seats=n*5, strict_hit=column("strict_hit"), wide_hit=column("wide_hit"),
                strict_exact=column("strict_exact"), wide_exact=column("wide_exact"),
                gained=sum(r["wide_exact"] > r["strict_exact"] for r in rows),
                lost=sum(r["wide_exact"] < r["strict_exact"] for r in rows),
                better=sum(r["wide_hit"] > r["strict_hit"] for r in rows),
                worse=sum(r["wide_hit"] < r["strict_hit"] for r in rows),
                removed=column("removed"), back=column("back"),
                back_days=sum(bool(r["back_targets"]) for r in rows),
                back_targets=sum(len(r["back_targets"].split()) for r in rows))


def summarize(rows):
    for omit in ("", "600584"):
        for mode in ("dip", "jump"):
            cases = [r for r in rows if r["mode"] == mode and r["omit"] == omit]
            for scope in ("any", "trigger"):
                sample = [r for r in cases if scope == "any" or r["triggered"]]
                groups = {"all": sample, "before2026": [r for r in sample if r["day"] < "20260101"]}
                for year in sorted({r["day"][:4] for r in sample}):
                    groups[year] = [r for r in sample if r["day"].startswith(year)]
                for name, sub in groups.items():
                    yield dict(omit=omit, mode=mode, scope=scope, group=name, **counts(sub))


if __name__ == "__main__":
    rows = list(evaluate(*prices()))
    assert len(rows) == (packed.COUNT-20)*4
    summary = list(summarize(rows))
    save("summary", summary, OUT)
    save("pairs", [r for r in rows if not r["omit"]], OUT)
    save("failures", [r for r in rows if r["triggered"] and not r["omit"]
                      and min(r["wide_exact"], r["strict_exact"]) == 0], OUT)
    print(rows[0]["day"], rows[-1]["day"])
    for item in summary:
        if item["group"] == "all" and not item["omit"]:
            print(item)
