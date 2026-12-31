# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_prices293.py。V293.md。原105历史十点价格最小变动、前五区间与ETF方向。
# 只读本机既有行情及V289历史账，不补数据。仅诊断排序，不模拟新成交。
import csv
import json
from pathlib import Path
from zipfile import ZipFile

from check_gap292 import validate_market
from main_data import ROOT
from price_interval293 import cut_points, evaluate, fund_result, grid, price_ok, ranking
from rank_gap292 import ETF, prepare
from selection_core import assemble_pool, market_cache

BASE = Path(__file__).resolve().parent
OUT = ROOT/"v293"


def read(name):
    with (BASE/name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write(name, rows):
    assert rows
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT/(name+".csv")).open("w", encoding="utf8", newline="") as f:
        table = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        table.writeheader()
        table.writerows(rows)


def table_row(m, i, j):
    bars = m.bars[i, 26:31, j]
    assert len(bars) == 5
    return dict(price=float(bars[-1, 3]), volume=float(bars[-1, 4]), ref=float(m.reference[i, j]),
                low=float(bars[:, 2].min()), high=float(bars[:, 1].max()))


def score(s, m, i, controls, results, details):
    day = s["day"]
    before = prepare(day, s["dates"], s["prior"])
    prices = {c: table_row(m, i, j) for j, c in enumerate(m.codes)}
    fund = prices.pop(ETF)
    assert fund["volume"] > 0
    cut = cut_points(fund["ref"], s["prior"][ETF])
    anchor = fund_result(fund["price"], fund["low"], fund["high"], cut)
    assert anchor["mode"] == s["mode"]
    status = evaluate(prices)
    for side in ("dip", "jump"):
        control = controls[day, side]
        order = before["order"][side]
        info = ranking(order, status)
        triggered = side == s["mode"]
        target = info["names"]
        assert " ".join(target) == control["targets"] and info["depth"] == int(control["depth"])
        assert triggered == bool(int(control["triggered"]))
        if triggered:
            assert target == s["targets"]
        nearest = info["critical"][0]
        movers = info["movable"]
        # Re-evaluate every possible one-cent single-symbol perturbation without a prefix shortcut.
        tick_set = set()
        for c in order:
            q = prices[c]
            if not q["volume"]:
                continue
            x = grid(q["price"], 100)
            for p in (x-1, x+1):
                new = price_ok(p, q["ref"])
                alternate = [k for k in order if (new if k == c else status["fixed"][k])][:5]
                if alternate != target:
                    tick_set.add(c)
        assert tick_set == {v["code"] for v in info["critical"] if v["distance"] == 1}
        results.append(dict(day=day, side=side, triggered=int(triggered), **anchor,
                            prices_in_range=len(movers), tick_names=len(tick_set),
                            closest=nearest["code"], distance=nearest["distance"],
                            next_cents=nearest["nearest"], target=" ".join(target),
                            closest_reachable=movers[0]["code"] if movers else "",
                            reachable_cents=movers[0]["in_range"] if movers else ""))
        if triggered:
            for v in info["critical"]:
                c = v["code"]
                q = prices[c]
                details.append(dict(day=day, side=side, **v, reference=q["ref"],
                                    bar_low=q["low"], bar_high=q["high"]))


def run():
    if not __debug__:
        raise RuntimeError("requires assertions")
    OUT.mkdir(parents=True, exist_ok=True)
    codes = sorted(r["code"] for r in read("original105.csv"))
    cached = market_cache(codes, OUT)
    assert len(cached[0]) == 106 and len(cached[1]) == 1437
    assert str(cached[1][0].date()) == "2020-09-01" and str(cached[1][-1].date()) == "2026-08-06"
    print("Validated", len(cached[0]), len(cached[1]), cached[1][0], cached[1][-1], flush=True)
    m = assemble_pool("original", codes, cached[0], cached[1])
    controls = {(r["day"], r["side"]): r for r in read("V292_groups.csv") if r["hidden"] == "1"}
    assert len(controls) == 1680
    results = []
    details = []
    first = m.days.get_loc("2022-01-04")
    with ZipFile(ROOT/"v289"/"historical_only.zip") as z:
        assert len(z.namelist()) == 1105
        left = 0
        for i, name in enumerate(sorted(z.namelist()), first):
            s = json.loads(z.read(name))
            validate_market(s, m, i)
            if left == 0:
                score(s, m, i, controls, results, details)
            left = s["left"]
    assert s["day"] == "20260728" and len(results) == 1680
    active = [x for x in results if x["triggered"]]
    assert len(active) == 47
    write("history", results)
    write("critical", details)
    for group in (results, active):
        print("rank tests", len(group), sum(bool(r["tick_names"]) for r in group),
              sum(bool(r["prices_in_range"]) for r in group))
    days = results[::2]
    print("fund tests", len(days), sum(r["fund_steps"] == 1 for r in days),
          sum(bool(r["fund_flip"]) for r in days))


if __name__ == "__main__":
    run()
