# -*- coding: utf-8 -*-
# python Stragety/Impulse/frontier328.py  只用原105与V318分钟包验证价格边界，见V328.md。
# 固定20日历史及成交额、十点价量条件。日高低限于事后核查，不进信号，不交易。
from collections import Counter
import csv
from math import comb
from math import log
from math import prod
from statistics import median
from statistics import stdev
from zipfile import ZipFile

import numpy as np

from daily321 import ROOT
from daily321 import save
from gap320 import native
import inputs318 as source


OUT = ROOT/"v328"
MODES = ("dip", "jump")


def valid(price, ref):
    return 3 < price < 90 and abs(price/ref-1) < .093


def extent(low, high, ref, volume):
    assert 0 < low <= high and ref > 0 and volume >= 0
    if not volume:
        return "out"
    left = round(low*100)
    right = round(high*100)
    assert abs(left-low*100) < 1e-6 and abs(right-high*100) < 1e-6
    if valid(left/100, ref) and valid(right/100, ref):
        return "must"
    # The admissible cent prices form a single interval.
    near = min(max(round(100*ref), max(301, left)), min(8999, right))
    if left <= near <= right and valid(near/100, ref):
        return "may"
    return "out"


def front(order, status, removals):
    # Keep the exact ordered prefixes and minimal forced skips. Optional skips are free.
    waiting = {(): 0}
    done = set()
    for code in order:
        flag = status[code]
        if flag == "out":
            continue
        assert flag in {"must", "may"}
        after = {}
        for prefix, skipped in waiting.items():
            nxt = prefix+(code,)
            if len(nxt) == 5:
                done.add(nxt)
            else:
                after[nxt] = skipped
            cost = skipped+int(flag == "must")
            if cost <= removals:
                after[prefix] = cost
        waiting = after
        if not waiting:
            break
    assert done and not waiting, "价格及量的假设不足以界定五只"
    return done


def list_count(order, status, removals):
    # For each possible last name, count admissible sets of four earlier names.
    fixed = 0
    optional = 0
    count = 0
    for code in order:
        if status[code] == "out":
            continue
        for used in range(max(0, fixed-removals), min(4, fixed)+1):
            if 4-used <= optional:
                count += comb(fixed, used)*comb(optional, 4-used)
        fixed += int(status[code] == "must")
        optional += int(status[code] == "may")
    assert fixed >= 5+removals
    return count


def score(codes, past, day):
    result = {}
    for c in codes:
        records = past[c]
        if median(x[2] for x in records) < 1e8:
            continue
        last = records[-1]
        ratios = [x[0]/x[1] for x in records]
        today = day[c]
        result[c] = dict(dip=stdev(log(x) for x in ratios), jump=prod(ratios[:10]),
                         status=extent(today[0], today[1], today[2], today[3]),
                         wide=last[3] > 0 and 3 < last[0] < 90,
                         strict=last[3] > 0 and valid(last[0], last[1]))
    return result


def ordered(records, mode):
    return sorted(records, key=lambda c: (-records[c][mode], c))


def inputs():
    if not __debug__:
        raise RuntimeError("请开启断言")
    with source.INDEX.open(encoding="utf8", newline="") as stream:
        manifest = list(csv.DictReader(stream))
    history = {}
    quotes = {}
    daily = {}
    with ZipFile(source.PACK) as z:
        source.verify_index(z, manifest)
        dates = source.checked(z, manifest[0]).decode("ascii").splitlines()
        assert dates == sorted(set(dates)) and len(dates) == source.COUNT and dates[0] == "20200901"
        assert dates[-1] == "20260806"
        for item in manifest[1:]:
            c = item["filename"][:6]
            array = np.frombuffer(source.checked(z, item), dtype="<f8").reshape(source.COUNT, source.WIDTH)
            bars = source.validate(c, array)
            ref = array[:, -3].tolist()
            volume = bars[:, :, 4].sum(axis=1).tolist()
            history[c] = list(zip(bars[:, -1, 3].tolist(), ref, bars[:, :, 5].sum(axis=1).tolist(), volume, strict=True))
            daily[c] = list(zip(bars[:, :, 2].min(axis=1).tolist(), bars[:, :, 1].max(axis=1).tolist(),
                                ref, volume, strict=True))
            quotes[c] = [dict(close=float(x[3]), ref=r, volume=float(x[4]))
                         for r, x in zip(ref, bars[:, 30], strict=True)]
    return dates, history, quotes, daily


def calibration(dates, history, quotes, daily):
    q = native()
    assert set(q.CODES) == set(history) == set(daily) == set(quotes)
    for i in range(20, len(dates)):
        past = {c: rows[i-20:i] for c, rows in history.items()}
        today = {c: bars[i] for c, bars in daily.items()}
        ten = {c: rows[i] for c, rows in quotes.items()}
        result = q.new_day(None, dates[i], dates[i-20:i], past, ten, {})
        rankings = score(q.STOCKS, past, today)
        flags = {c: row["status"] for c, row in rankings.items()}
        active = {c for c in rankings if ten[c]["volume"] > 0 and valid(ten[c]["close"], ten[c]["ref"])}
        quiet = {c for c in q.STOCKS if today[c][3] and ten[c]["volume"] == 0}
        assert len(active) == result["eligible"] >= 5
        assert all(flags[c] != "out" for c in active)
        assert all(c in active or c in quiet for c in flags if flags[c] == "must")
        for mode in MODES:
            order = ordered(rankings, mode)
            actual = tuple(c for c in order if c in active)[:5]
            triggered = result["mode"] == mode
            if triggered:
                assert list(actual) == result["targets"]
            none = list_count(order, flags, 0)
            one = list_count(order, flags, 1)
            missed = [c for c in order[:order.index(actual[-1])]
                      if flags[c] == "must" and c not in actual]
            assert set(missed) <= quiet and none <= one
            if one < 5000:
                small = front(order, flags, 0)
                large = front(order, flags, 1)
                assert len(small) == none and len(large) == one and small <= large
                assert (actual in small) == (len(missed) == 0)
                assert (actual in large) == (len(missed) <= 1)
            yield dict(day=dates[i], mode=mode, triggered=int(triggered), quiet=len(quiet),
                       missed=" ".join(missed), actual=" ".join(actual), lists0=none, lists1=one,
                       unique=int(none == 1), covered0=int(not missed), covered1=int(len(missed) <= 1))


def summarize(rows):
    for mode in MODES:
        for scope in ("all", "triggers"):
            cases = [r for r in rows if r["mode"] == mode and (scope == "all" or r["triggered"])]
            for period in ["all"]+sorted({r["day"][:4] for r in cases}):
                sub = [r for r in cases if period == "all" or r["day"].startswith(period)]
                totals = Counter()
                for r in sub:
                    totals.update({key: r[key] for key in ("unique", "covered0", "covered1")})
                yield dict(mode=mode, scope=scope, year=period, count=len(sub),
                           quiet_days=sum(r["quiet"] > 0 for r in sub), more_than_one=sum(r["quiet"] > 1 for r in sub),
                           unique=totals["unique"], unique_wrong=sum(r["unique"] and not r["covered0"] for r in sub),
                           covered0=totals["covered0"], covered1=totals["covered1"],
                           max_lists0=max(r["lists0"] for r in sub), max_lists1=max(r["lists1"] for r in sub))


if __name__ == "__main__":
    rows = list(calibration(*inputs()))
    assert len(rows) == 2*(source.COUNT-20)
    summary = list(summarize(rows))
    save("calibration", summary, OUT)
    save("old", rows, OUT)
    for row in summary:
        if row["year"] == "all":
            print(row)
