# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_trial310.py。先执行trial_cash310.py --study，见V310.md。
# 从成交与权益独立分解每只股票的峰谷差、当时权重和结清损益。只读本机缓存，不连接账户。
import csv
import math

import numpy as np

from trial_cash310 import OUT, market, model, read, save, simulate, stamp


def contribution(code, states, marks, start):
    size = 241*len(states)+1
    flows = np.zeros(size)
    shares = np.zeros(size, dtype=np.int64)
    prices = np.zeros(size)
    for offset, s in enumerate(states):
        i = start+offset
        begin = 241*offset+1
        prices[begin:begin+241] = marks[code]["price"][i]
        if code in s["actions"]:
            action = s["actions"][code]
            shares[begin] += action[2]
            flows[begin] += action[4]
        for o in s["orders"].values():
            if o["code"] != code:
                continue
            for label, trade in o["deals"].items():
                t = begin+int(label)
                qty = o["side"]*trade[0]
                shares[t] += qty
                flows[t] -= trade[1]*qty+trade[2]
    n = shares.cumsum()
    assert all(n[241*(k+1)] == s["positions"].get(code, 0) for k, s in enumerate(states))
    assert n.min() >= 0 and n[-1] == 0
    value = n*prices
    return dict(shares=n, value=value, pnl=value+flows.cumsum())


def dissect(row, states, marks, start):
    pieces = {c: contribution(c, states, marks, start) for c in row["names"].split()}
    capital = row["cash"]
    nav = sum(x["pnl"] for x in pieces.values())+capital
    assert abs(nav[-1]-row["final_cash"]) < 1e-5
    def locate(label):
        if label == "start":
            return 0
        k = [s["day"] for s in states].index(label[:8])
        minute = next(n for n in range(241) if stamp(states[k]["day"], n) == label)
        return k*241+minute+1
    high = locate(row["peak"])
    low = locate(row["trough"])
    assert high <= low and abs(nav[:low+1].max()-nav[high]) < 1e-5
    prices = np.round(nav, 8)
    ratios = prices/np.maximum.accumulate(prices)
    assert int(np.argmin(ratios)) == low and int(np.argmax(prices[:low+1])) == high
    worst = np.min(ratios-1)*100
    assert abs(worst-row["dd"]) < 1e-6 and abs(nav[high]-nav[low]-row["peak_loss"]) < 1e-5
    result = {}
    for c, x in pieces.items():
        loss = x["pnl"][high]-x["pnl"][low]
        result[c] = dict(peak_qty=int(x["shares"][high]), trough_qty=int(x["shares"][low]),
                         weight=round(float(x["value"][high]/nav[high]*100), 8),
                         loss=round(float(loss), 8), points=round(float(loss/nav[high]*100), 8),
                         net=round(float(x["pnl"][-1]), 8))
    assert abs(math.fsum(r["points"] for r in result.values())+row["dd"]) < 1e-6
    return result


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    native = model()
    bundle = market(native)
    desk = bundle[0]
    with (OUT/"paths.csv").open(encoding="utf8") as f:
        cases = {(x["start"], int(float(x["cash"]))): x for x in csv.DictReader(f)
                 if x["qualified"] == "1" and x["kind"] == "fixed"}
    previous = {(x["start"], x["code"]): float(x["net"]) for x in read("V306_stocks.csv")}
    risk = {x["start"]: x for x in read("V308_cases.csv") if x["rule"] == "original"}
    output = []
    for event in read("V306_rounds.csv"):
        day = event["start"]
        if event["qualified"] != "1" or any((day, k) not in cases for k in (30000, 50000)):
            continue
        pieces = {}
        names = desk.calendar[day]["targets"].split()
        for k in (30000, 50000):
            states = []
            row = simulate(native, desk, bundle[1], event, names, "fixed", k*100, states)
            ref = cases[day, k]
            changes = {key: (v, ref[key]) for key, v in row.items() if str(v) != ref[key]}
            assert not changes, (day, k, changes)
            pieces[k] = dissect(row, states, bundle[1], desk.days.index(day))
            if k == 50000 and day in risk:
                assert all(str(row[key]) == risk[day][key] for key in ("dd", "peak", "trough"))
        for code in names:
            base = pieces[50000][code]
            small = pieces[30000][code]
            assert abs(base["net"]-previous[day, code]) < 1e-5
            output.append(dict(start=day, mode=event["mode"], code=code,
                               **{"three_"+key: val for key, val in small.items()},
                               **{"five_"+key: val for key, val in base.items()},
                               delta=round(small["points"]-base["points"], 8)))
    save("contributions", output)
    print("paired stock records", len(output))


if __name__ == "__main__":
    run()
