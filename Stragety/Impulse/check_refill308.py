# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_refill308.py。先运行refill_risk308.py，见V308.md。
# 按原档案核对成交，逐分钟独立累计现金、股数和回撤，不重复使用原回撤函数。
from collections import defaultdict
import csv
import json
from zipfile import ZipFile

from main_data import times
from refill_risk308 import BASE, OUT, ROOT, data, read
from selection_core import calendar


def table(name):
    with (OUT/(name+".csv")).open(encoding="utf8") as handle:
        return list(csv.DictReader(handle))


def reconcile(fills, starts):
    reference = {}
    for day in starts:
        with ZipFile(ROOT/"v305"/(day+".zip")) as z:
            for member in sorted(z.namelist())[:12]:
                state = json.loads(z.read(member))
                for key, order in state["orders"].items():
                    assert order["side"] == 1
                    for minute, deal in order["deals"].items():
                        reference[day, key, minute] = (deal[0], deal[1])
    for row in read("V306_sells.csv"):
        if row["start"] not in starts:
            continue
        order_id = "I"+row["day"]+row["minute"]+row["code"]
        for item in row["deals"].split():
            part = item.split("/")
            reference[row["start"], order_id, part[0]] = (-int(part[1]), float(part[2]))
    count = len(reference)
    for r in fills:
        if r["rule"] == "original":
            assert reference.pop((r["start"], r["order"], r["minute"])) == (int(r["qty"]), float(r["price"]))
    assert not reference
    return count


def replay(case, sessions, by_time, dates, grid, m, marks):
    holdings = {}
    cash = float(BASE)
    receivable = {}
    peak = cash
    high_stamp = "start"
    deepest = 0.
    start = case["start"]
    rule = case["rule"]
    first = dates.index(start)
    for offset, rec in enumerate(sessions):
        i = first+offset
        day = dates[i]
        assert day == rec["day"]
        income = 0.
        for c, n in holdings.items():
            j = m.codes.index(c)
            assert m.split[i, j] == 1.
            income += float(m.div[i, j])*n
        if income:
            receivable[i+5] = income
        cash += receivable.pop(i, 0.)
        due = sum(receivable.values())
        assert abs(cash-float(rec["beginning"])) < 1e-5 and abs(due-float(rec["due"])) < 1e-5
        gross = defaultdict(float)
        costs = defaultdict(float)
        values = []
        for minute in range(241):
            for fill in by_time.pop((start, rule, day, minute), []):
                code = fill["code"]
                qty = int(fill["qty"])
                price = float(fill["price"])
                o = fill["order"]
                assert minute <= 110
                bar = m.bars[i, minute, m.codes.index(code)]
                assert price == bar[1 if qty > 0 else 2] and bar[4]*.01 >= abs(qty)
                gross[o] += abs(qty)*price
                tax = float(m.sell_tax[i]) if qty < 0 else 0.
                charged = gross[o]*(.00152+tax)+max(5., .0003*gross[o])
                fee = charged-costs[o]
                costs[o] = charged
                assert abs(fee-float(fill["fee"])) < 1e-6
                holdings[code] = holdings.get(code, 0)+qty
                assert holdings[code] >= 0
                if not holdings[code]:
                    del holdings[code]
                cash -= price*qty+fee
            value = cash+due+sum(n*marks[c]["price"][i, minute] for c, n in holdings.items())
            values.append(value)
            if value > peak:
                peak = value
                high_stamp = grid[i, minute]
            loss = 100*(value/peak-1)
            if loss < deepest:
                deepest = loss
                pair = (high_stamp, grid[i, minute])
                amounts = (peak, value)
        assert abs(float(rec["cash"])-cash) < 1e-5
        assert abs(float(rec["minimum"])-min(values)) < 1e-5
        assert abs(float(rec["maximum"])-max(values)) < 1e-5
        assert abs(float(rec["nav"])-values[-1]) < 1e-5
        assert rec["holdings"] == " ".join(f"{c}={n}" for c, n in sorted(holdings.items()))
    assert not holdings and not receivable and abs(float(case["cash"])-cash) < 1e-5
    assert abs(deepest-float(case["dd"])) < 1e-6
    assert pair == (case["peak"], case["trough"]), (start, rule, pair, case["peak"], case["trough"])
    assert abs(amounts[0]-float(case["peak_nav"])) < 1e-5
    assert abs(amounts[1]-float(case["trough_nav"])) < 1e-5


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    bundle = data()
    desk = bundle[0]
    stamps = times(calendar())[-len(desk.days)*241:]
    grid = stamps.strftime("%Y%m%d %H:%M").to_numpy().reshape(-1, 241)
    cases = table("cases")
    fills = table("fills")
    timeline = table("timeline")
    count = reconcile(fills, {r["start"] for r in cases})
    by_time = defaultdict(list)
    sessions = defaultdict(list)
    for r in fills:
        by_time[r["start"], r["rule"], r["day"], int(r["minute"])].append(r)
    for r in timeline:
        sessions[r["start"], r["rule"]].append(r)
    for case in cases:
        rows = sessions.pop((case["start"], case["rule"]))
        replay(case, rows, by_time, desk.days, grid, desk.m, bundle[1])
    assert not by_time and not sessions and len(cases) == 57
    print("archive fills", count, "all fills", len(fills), "minute valuations", len(timeline)*241)


if __name__ == "__main__":
    run()
