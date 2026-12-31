# -*- coding: utf-8 -*-
# python Stragety/Impulse/review_prices293.py。已存的12月21、22、28日。见V293.md。
# python Stragety/Impulse/review_prices293.py --day31 只核对当天已验收的十点结果，不主动取数。
# 两源共用腾讯参考价和分钟量。两列排序均为假设方向，不判断持仓，不写观察账本。
import argparse
from hashlib import sha256
import json
from statistics import median

import archive_input_core as old
from check_prices293 import write
from main_data import ROOT
from paired_core import parse_pair
from price_interval293 import evaluate, exact, fund_mode, fund_result, grid, ranking
from quotes94 import CODES
from rank_gap292 import ETF, prepare
from watch_review_core import limits, order

SIDES = ("dip", "jump")


def prior_case(day, prior, folder):
    assert prior["codes"] == CODES and prior["dates"][-1] < day
    dates = [d.replace("-", "") for d in prior["dates"]]
    historical = order(prior)
    plans = []
    for value in ("turnover", "upper"):
        history = {c: [(prior["close"][i][j], prior["reference"][i][j], prior[value][i][j]) for i in range(20)]
                   for j, c in enumerate(CODES)}
        plan = prepare(day.replace("-", ""), dates, history)
        for side in SIDES:
            assert plan["order"][side] == [c for c in historical[side] if median(b[2] for b in history[c]) >= 1e8]
        plans.append(plan["order"])
    assert plans[0] == plans[1]
    refs = {c: exact(prior["close"][-1][j]) for j, c in enumerate(CODES)}
    return day, folder, plans[0], refs, limits(prior), None


def archived():
    from Impulse_v116_segment import run as verify_segment
    anchors = old.verify_inputs()
    bars = old.seed()
    prior = {k: [r[k] for r in bars] for k in ("close", "reference", "turnover", "upper")}
    prior.update(dates=[r["day"] for r in bars], codes=CODES)
    first = old.DAYS[0]
    second = old.DAYS[1]
    yield prior_case(first, prior, old.archives(first)[0])
    yield prior_case(second, anchors[first]["prior"], old.archives(second)[0])
    folder = ROOT/"v116/2026-12-28/morning"
    record = (folder/"record.json").read_bytes()
    assert sha256(record).hexdigest() == "42dde0d5f5f114b264bfa43b2e79620dfc3aa86db1c452f2ddd6392abd79c99e"
    verify_segment(False)
    assert (folder/"record.json").read_bytes() == record
    yield prior_case("2026-12-28", anchors[old.DAYS[-1]]["prior"], folder)


def case31():
    import capture279 as collector
    config = collector.inputs()
    report = collector.replay(*config, until="first")[1]
    if report["status"]["morning"] != "ok":
        raise ValueError("V279十点批次尚未通过，不读取或推断名单")
    plan = config[0]
    refs = {c: exact(v) for c, v in config[1].items()}
    cut = tuple(exact(plan[s+"_ratio"])*refs[ETF] for s in SIDES)
    assert report["orders_allowed"] is False and report["hold_state"] == "unknown"
    return (collector.DAY, collector.folder("morning"), {s: plan[s] for s in SIDES},
            refs, cut, report["results"]["morning"])


def extract(day, folder, refs):
    prices = {}
    for c in CODES:
        minute = json.loads((folder/(c+"_minute.json")).read_bytes())
        five = json.loads((folder/(c+"_five.json")).read_bytes())
        q = parse_pair(c, day, minute, five)
        assert refs[c] == exact(q[0])
        bar = next(x for x in five if x["day"] == day+" 10:00:00")
        prices[c] = dict(price=q[2], other=q[3], low=bar["low"], high=bar["high"], ref=q[0], volume=q[1])
    return prices


def analyze(day, quotes, ranks, cut, expected):
    assert set(quotes) == set(CODES)
    f = quotes[ETF]
    anchor = fund_result(f["price"], f["low"], f["high"], cut)
    other_mode = fund_mode(grid(f["other"], 1000), cut)
    assert f["volume"] > 0
    stocks = {c: v for c, v in quotes.items() if c != ETF}
    bar = evaluate(stocks)
    mixed = evaluate({c: dict(q, low=min(q["price"], q["other"]), high=max(q["price"], q["other"]))
                      for c, q in stocks.items()})
    other = evaluate({c: dict(q, price=q["other"]) for c, q in stocks.items()})
    discord = sorted(c for c in stocks if bar["fixed"][c] != other["fixed"][c])
    gap = {c: abs(grid(q["price"], 100)-grid(q["other"], 100)) for c, q in stocks.items()}
    largest = max(gap, key=gap.get)
    different = sum(bool(v) for v in gap.values())
    if expected:
        assert expected["conditional"] == anchor["mode"] and expected["five"]["conditional"] == other_mode
        assert expected["different_prices"] == different+int(f["price"] != f["other"])
    results = []
    for side in SIDES:
        scores = ranks[side]
        base = ranking(scores, bar)
        secondary = ranking(scores, other)
        interval = ranking(scores, mixed)
        assert base["names"] == interval["names"]
        if not interval["movable"]:
            assert base["names"] == secondary["names"]
        if expected:
            assert expected["groups"][side][:5] == base["names"]
            assert expected["five"]["groups"][side][:5] == secondary["names"]
        closest = base["critical"][0]
        results.append(dict(day=day, side=side, stock_price_diffs=different, largest_gap_cents=gap[largest],
                            largest_code=largest, eligibility_diffs=len(discord), changed=" ".join(discord),
                            primary=" ".join(base["names"]), secondary=" ".join(secondary["names"]),
                            inside_pair=" ".join(r["code"] for r in interval["movable"]),
                            inside_bar=" ".join(r["code"] for r in base["movable"]),
                            closest=closest["code"], distance=closest["distance"],
                            primary_fund=f["price"], other_fund=f["other"], fund_primary=anchor["mode"],
                            fund_other=other_mode, fund_steps=anchor["fund_steps"], fund_flip=anchor["fund_flip"]))
    return results


def run(today):
    if not __debug__:
        raise RuntimeError("requires assertions")
    rows = []
    for day, folder, ranks, refs, cut, expected in ([case31()] if today else archived()):
        results = analyze(day, extract(day, folder, refs), ranks, cut, expected)
        rows.extend(results)
        print(day, "price differences", results[0]["stock_price_diffs"],
              "eligibility", results[0]["eligibility_diffs"], "fund", results[0]["fund_primary"],
              results[0]["fund_other"], flush=True)
    write("day31" if today else "archive", rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--day31", action="store_true")
    run(p.parse_args().day31)
