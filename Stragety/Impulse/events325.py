# -*- coding: utf-8 -*-
# python Stragety/Impulse/events325.py  复核两份公司事件，比较原始与状态核实后的前夜名单，见V325.md。
# 日线诊断。只在既往统计中按公告标记停牌，零量额，当日无开盘价。原策略/十点交易条件不变。
import csv
from hashlib import file_digest

import pandas as pd

import daily321 as d
from picks321 import plans
from picks321 import tally
from prices322 import HORIZON
from prices322 import SIDE
from prices322 import average
from prices322 import diff
from prices322 import metrics
from prices322 import price
from prices322 import tidy


OUT = d.ROOT/"v325"
SHARED = d.ROOT/"dot_late_daily_probe_20270102"/"shared_close.parquet"
HALT = "002129"
CASH = "600763"
EX = "2026-11-25"
FIRST = "2026-11-02"
RESUME = "2026-11-16"


def confirmed(data):
    raw = data["book"][HALT]
    days = [day for day in data["calendar"] if FIRST <= day < RESUME]
    assert len(days) == 10 and list(sorted(set(data["calendar"])-set(raw))) == days
    assert not d.events([HALT])
    assert raw[RESUME]["ref"] == raw["2026-10-30"]["close"]
    assert d.events([CASH]) == {(CASH, EX): .45}
    with SHARED.open("rb") as stream:
        assert file_digest(stream, "sha256").hexdigest() == "ce5a39d85ca4f4aaefb93c0a11a900b0f0e5c3603ae5c9769ec906b2207a061c"
    shared = pd.read_parquet(SHARED, filters=[("instrument", "=", "sh.600763")]).sort_values("date")
    expected = [day for day in data["calendar"] if RESUME <= day <= "2026-12-09"]
    assert shared.date.astype(str).tolist() == expected and shared.adjusted_valid.all()
    records = []
    previous = None
    for r in shared.itertuples():
        day = str(r.date)
        bar = data["book"][CASH][day]
        assert r.raw_close == bar["close"] and abs(r.raw_close*r.factor-r.hfq_close) < .00001
        if previous is not None:
            error = (r.hfq_close/previous.hfq_close-bar["close"]/bar["ref"])*10000
            records.append(dict(day=day, raw=bar["close"], reference=round(bar["ref"], 4),
                                dividend=bar["dividend"], factor=r.factor, change_bp=round(error, 6)))
        previous = r
    flagged = [r["day"] for r in records if abs(r["change_bp"]) > 10]
    assert flagged == [EX, "2026-11-26"]
    by_day = {r["day"]: r for r in records}
    before = by_day["2026-11-24"]
    after = by_day["2026-11-26"]
    assert before["factor"] == by_day[EX]["factor"]
    assert abs(after["factor"]/before["factor"]-34.47/34.02) < .00001
    assert by_day[EX]["reference"] == 34.02
    return days, records


def stop_view(data, days, corrected):
    # A state for history only. The raw open-price table remains untouched.
    raw = data["book"][HALT]
    stock = dict(raw)
    close = raw["2026-10-30"]["close"]
    for day in days:
        assert day not in raw and FIRST <= day < RESUME
        stock[day] = dict(close=close, ref=close, volume=0, amount=0)
    market = dict(data["book"])
    market[HALT] = stock
    assert data["blocked"] == {CASH}
    return dict(data, book=market, blocked=set() if corrected else data["blocked"])


def rows_for(name, view, raw, saved):
    dates = view["calendar"]
    start = dates.index(d.FIRST)
    for i in range(start, len(dates)):
        day = dates[i]
        result = plans(view, i)
        for mode, length in HORIZON.items():
            codes = result[0][mode]
            baseline = saved[day, mode]
            period = dates[i:i+length+1]
            ready = len(period) == length+1
            returns = {}
            reasons = {}
            for code in sorted(set().union(*codes.values())):
                value = price(raw[code], period, code in view["blocked"]) if ready else (None, "tail")
                returns[code] = value[0]
                reasons[code] = value[1]
            old = codes["original"][:5]
            new = codes["combined"][:5]
            gap = diff(old, new, returns)
            row = dict(case=name, day=day, asof=dates[i-1], mode=mode, offset=(i-start)%length,
                       end=period[-1] if ready else "", complete=int(not result[2]), unknown=" ".join(result[2]),
                       common=len(set(old)&set(new)), gap=gap,
                       missing=" ".join(c for c, status in reasons.items() if status == "open"),
                       disputed=" ".join(c for c, status in reasons.items() if status == "disputed"))
            for key in SIDE:
                names = codes[key][:5]
                row[key+"_codes"] = " ".join(names)
                row[key+"_n"] = len(codes[key])
                row[key+"_changed"] = int(row[key+"_codes"] != baseline[key])
                row[key] = average(returns, names)
                control = average(returns, codes[key])
                row[key+"_market"] = control
                row[key+"_edge"] = row[key]-control if gap is not None and control is not None else None
            yield row


def load(name):
    with (d.HERE/name).open(encoding="utf8", newline="") as f:
        result = {(r["day"], r["mode"]): r for r in csv.DictReader(f)}
    assert len(result) == 198
    return result


def baseline_check(rows, saved):
    for r in tidy(rows):
        prior = saved[r["day"], r["mode"]]
        assert not r["original_changed"] and not r["combined_changed"]
        for key in ("common", "complete", "unknown", "end", "missing", "disputed", "gap",
                    "original", "combined", "original_edge", "combined_edge", "original_market", "combined_market"):
            assert prior[key] == ("" if r[key] is None else str(r[key])), (key, r["day"])


def overlap(name, rows, members):
    for mode in HORIZON:
        for scope in ["all", "complete"]:
            selected = [dict(r, original=r["original_codes"], combined=r["combined_codes"])
                        for r in rows if r["mode"] == mode and (scope == "all" or r["complete"])]
            fields = tally(selected, scope, mode, members)
            yield dict(case=name, **fields,
                       changed_old=sum(r["original_changed"] for r in selected),
                       changed_new=sum(r["combined_changed"] for r in selected))


def run():
    data = d.source_inputs()
    d.verify(data)
    evidence = confirmed(data)
    source = load("V321_picks.csv")
    paired = []
    totals = []
    details = []
    for name, view in [("original", data), ("halt", stop_view(data, evidence[0], False)),
                       ("announced", stop_view(data, evidence[0], True))]:
        rows = list(rows_for(name, view, data["book"], source))
        if name == "original":
            baseline_check(rows, load("V322_pairs.csv"))
        assert len(rows) == 198
        paired.extend(rows)
        totals.extend(dict(case=name, **r) for r in metrics(rows))
        details.extend(overlap(name, rows, data["members"]))
    d.save("events", evidence[1], OUT)
    d.save("pairs", tidy(paired), OUT)
    d.save("summary", tidy(totals), OUT)
    d.save("overlap", details, OUT)
    print("cash", [r for r in evidence[1] if abs(r["change_bp"]) > 10])
    for r in details:
        if r["group"] == "complete":
            print(r["case"], r["mode"], r["days"], r["same"], r["seats"], r["changed_old"], r["changed_new"])


if __name__ == "__main__":
    run()
