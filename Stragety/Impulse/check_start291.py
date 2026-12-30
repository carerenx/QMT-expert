# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_start291.py。见V291.md。按V290三种输入检验独立脚本全部起点的前向计时。
# 核验启动前已收盘的分钟表，后续只推进信号时钟，不重复模拟每一笔买卖。
import json
from zipfile import ZipFile

from check_native291 import fund_frame, markets, model, read, write
from main_data import ROOT
from paper_clock289 import inspect


def evaluate(q, prices, dates, frame, ten, daily):
    info = q.reduce_prior(frame, dates[-11:])
    assert info["status"] == "ok" and len(info["rows"]) == 11
    assert [x["day"] for x in info["rows"]] == dates[-11:]
    assert [x["ten"] for x in info["rows"]] == ten
    assert all(x["count"] == 241 for x in info["rows"])
    bounds = q.daily_bounds(daily)
    none = q.clock_seed(dates, prices, [], dict(status="not_read"))
    high = q.clock_seed(dates, prices, bounds, dict(status="missing"))
    fine = q.clock_seed(dates, prices, bounds, info)
    assert [none[0], high[0], fine[0]] == ["none", "daily", "ten"]
    return [none[1], high[1], fine[1]]


def simulate(q, potential, idx, initial):
    active = initial
    plain = list(range(12))
    first = ""
    paper = ""
    hits = 0
    cold = 0
    for row in potential[idx:]:
        trigger = row["potential"]
        fresh = not cold and trigger != "cash"
        cold = cold-1 if cold else {"cash": 0, "dip": 11, "jump": 2}[trigger]
        status = q.clock_step(active, plain, trigger, fresh)
        if fresh and not paper:
            paper = row["day"]
        if status["conditional"]:
            assert row["fresh"]
            hits += 1
            if not first:
                first = row["day"]
        active = status["after"]
        plain = status["plain_after"]
        assert cold in active and row["left"] in active and set(active) <= set(plain)
    return first, hits, paper


def run():
    if not __debug__:
        raise RuntimeError("requires assertions")
    q = model()
    payload = markets()
    m = payload[0]
    tape = payload[1]
    fund = fund_frame(m, tape)
    daily = fund.groupby(fund.index.str[:8], sort=True).agg({"high": "max", "low": "min"})
    dates = m.days.strftime("%Y%m%d").tolist()
    assert daily.index.tolist() == dates
    expected = read("V290_starts.csv")
    result = []
    with ZipFile(ROOT/"v289"/"historical_only.zip") as z:
        all_days = list(inspect((p, z.read(p)) for p in sorted(z.namelist())))
        assert len(expected) == len(all_days) == 1105
        for k, case in enumerate(expected):
            day = case["start"]
            i = dates.index(day)
            s = json.loads(z.read(day+".json"))
            assert all_days[k]["day"] == day and s["dates"] == dates[i-20:i]
            frame = fund.loc[dates[i-11]+"093000":dates[i-1]+"150000"]
            samples = evaluate(q, s["prior"]["510300"], s["dates"], frame,
                               tape[i-11:i, 30, 3].tolist(), daily.iloc[i-11:i])
            item = dict(start=day, rows=len(frame), paper=case["paper"])
            for name, before in zip(("none", "daily", "ten"), samples, strict=True):
                assert " ".join(map(str, before)) == case[name+"_states"]
                path = simulate(q, all_days, k, before)
                assert path == (case[name+"_first"], int(case[name+"_hits"]), case["paper"])
                item[name+"_states"] = len(before)
                item[name+"_first"] = path[0]
                item[name+"_hits"] = path[1]
            result.append(item)
    write("starts", result)
    print("Verified", len(result), "initials per method")
    for name in ("none", "daily", "ten"):
        print(name, sum(bool(r["paper"]) and r[name+"_first"] == r["paper"] for r in result),
              sum(r[name+"_hits"] for r in result))


if __name__ == "__main__":
    run()
