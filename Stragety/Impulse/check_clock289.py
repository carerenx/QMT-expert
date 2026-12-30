# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_clock289.py。离线验证V288新账的信号计时，见V289.md。
# 复核本机分钟缓存，生成只含历史模拟的日期文件，在每个起点独立验证12种初始状态。
import csv
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from check_paper288 import Market, model
from main_data import ROOT
from selection_core import assemble_pool, market_cache

OUT = ROOT/"v289"
BASE = Path(__file__).resolve().parent
ARCHIVE = OUT/"historical_only.zip"


def generate():
    assert __debug__
    OUT.mkdir(parents=True, exist_ok=True)
    q = model()
    cache = market_cache(q.STOCKS, OUT)
    assert len(cache[0]) == 106 and len(cache[1]) == 1437
    assert str(cache[1][0].date()) == "2020-09-01" and str(cache[1][-1].date()) == "2026-08-06"
    print("Verified", len(cache[0]), cache[1][0], cache[1][-1], flush=True)
    market = assemble_pool("original", q.STOCKS, cache[0], cache[1])
    desk = Market(market, q)
    with (BASE/"V288_sessions.csv").open(encoding="utf-8-sig", newline="") as f:
        baseline = list(csv.DictReader(f))
    assert len(baseline) == 1105
    first = desk.dates.index("20220104")
    assert desk.dates[first+1104] == "20260728"
    with ZipFile(ARCHIVE, "w", compression=ZIP_DEFLATED, compresslevel=3) as archive:
        for i, base in enumerate(baseline, first):
            state = desk.session(i)
            assert base["day"] == desk.iso[i] and state["day"] == desk.dates[i]
            assert base["mode"] == state["mode"] and int(base["left"]) == state["left"]
            assert base["picks"].split() == state["targets"] and int(base["refill"]) == state["refill"]
            assert abs(float(base["cash"])-state["cash"]) < 1e-6
            assert abs(float(base["due"])-sum(state["due"].values())) < 1e-6
            assert int(base["calls"]) == len(state["orders"])
            archive.writestr(state["day"]+".json", json.dumps(state, ensure_ascii=False, allow_nan=False,
                                                              separators=(",", ":"), sort_keys=True).encode("utf8"))
    print("Matched", len(baseline), "V288 sessions", flush=True)


def dump(name, rows):
    with (OUT/(name+".csv")).open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def simulate(rows, start):
    from paper_clock289 import INITIAL, advance, common

    # Independent reference: absolute index of the next eligible session per starting condition.
    ready = list(range(start, start+12))
    original = rows[start-1]["left"] if start else 0
    possible = INITIAL
    sync = None
    zero = None
    immediate = None
    fixed = None
    first = None
    first_original = None
    day12 = None
    distinct = None
    missed = 0
    before_sync = 0
    all_hits = 0
    for i in range(start, len(rows)):
        r = rows[i]
        tag = r["potential"]
        signal = tag != "cash"
        assert possible == {max(0, x-i) for x in ready}
        if len(possible) == 1 and sync is None:
            sync = i
        if possible == {0} and zero is None:
            zero = i
        if i == start+11:
            day12 = len(possible)
        actual = signal and i >= ready[original]
        assert actual == r["fresh"]
        if actual and first_original is None:
            first_original = i
        together = common(possible, tag)
        assert together == (signal and all(i >= x for x in ready))
        if together:
            assert actual
            all_hits += 1
            if first is None:
                first = i
        if signal and i >= ready[0]:
            if immediate is None:
                immediate = i
                distinct = sum(x <= i for x in ready)
            if i >= start+11 and fixed is None:
                fixed = i
            if not together:
                assert first is None
                before_sync += 1
        if actual and not together:
            missed += 1
        if signal:
            following = i+(12 if tag == "dip" else 3)
            ready = [following if i >= x else x for x in ready]
        possible = advance(possible, tag)
    if first is not None:
        assert start+11 <= zero <= first and immediate <= first_original <= first and fixed <= first
    def date(index):
        return rows[index]["day"] if index is not None else ""
    def wait(index, since):
        return index-since if index is not None else ""
    return dict(start=date(start), observed=len(rows)-start, first_paper=date(immediate),
                paper_initials=distinct, first_original=date(first_original), first_common=date(first),
                wait=wait(first, start), extra_paper=wait(first, immediate), extra_original=wait(first, first_original),
                unique=wait(sync, start), all_zero=wait(zero, start), states_day12=day12, fixed=date(fixed),
                premature=before_sync, skipped_original=missed, common_count=all_hits,
                opening=len(rows[first]["opening"]) if first is not None else "",
                due=round(rows[first]["due"], 6) if first is not None else "")


def verify():
    from paper_clock289 import inspect

    with ZipFile(ARCHIVE) as z:
        assert len(z.namelist()) == len(set(z.namelist())) == 1105
        rows = list(inspect((name, z.read(name)) for name in sorted(z.namelist())))
    assert len(rows) == 1105 and sum(r["fresh"] for r in rows) == 47
    starts = [simulate(rows, start) for start in range(len(rows))]
    grouped = []
    for i, r in enumerate(rows):
        if not r["fresh"]:
            continue
        linked = [x for x in starts if x["first_common"] == r["day"]]
        grouped.append(dict(day=r["day"], mode=r["potential"], targets=" ".join(r["targets"]),
                            starts=len(linked), opening=" ".join(r["opening"]), due=round(r["due"], 6),
                            last_start=linked[-1]["start"] if linked else ""))
    assert sum(x["starts"] for x in grouped) == sum(bool(s["first_common"]) for s in starts)
    assert sum(r["certain"] for r in rows) == starts[0]["common_count"]
    example = next((s for s in starts if s["fixed"] and s["fixed"] != s["first_common"]), None)
    dump("starts", starts)
    dump("rounds", grouped)
    print("Verified all", len(starts), "starts and", sum(s["observed"] for s in starts)*12, "branch-days")
    print("First counterexample", example)


if __name__ == "__main__":
    generate()
    verify()
