# -*- coding: utf-8 -*-
# python Stragety/Impulse/refill_risk308.py。V308.md。仅离线比较原105五万元急跌首轮，不接账户。
# 原组先半预算，第3日收盘相对首日十点调整后上涨才在第4日追加。对照一直半预算、固定追加。
# 原前五持12日，重评日起只卖，逐笔同步到241个分钟时标，核对权益、费用和收盘账。
import csv
from statistics import mean, median

import numpy as np

from check_native302 import model
from paired_pool307 import Study, confirm, purchase, rank, read
from selection_core import assemble_pool, market_cache
from single_exit306 import BASE, ROOT, liquidate, mark, rounded, worst


OUT = ROOT/"v308"
RULES = ("half", "original", "fixed")


def data():
    codes = model().STOCKS
    marks = {}
    cached = market_cache(codes, OUT, marks=marks)
    cache = cached[0]
    days = cached[1]
    assert set(cache) == set(marks) == set(codes) | {"510300"}
    assert len(cache) == 106 and str(days[0].date()) == "2020-09-01" and str(days[-1].date()) == "2026-08-06"
    for c, item in marks.items():
        assert item["price"].shape == item["traded"].shape == (1437, 241)
        assert np.array_equal(item["price"][:, -1], cache[c]["close"])
        assert np.array_equal(item["price"][:, :115], cache[c]["bars"][:, :, 3])
    print("verified", len(marks), len(days), "sessions at 241 labels", flush=True)
    return Study(assemble_pool("original", codes, cache, days)), marks


def stamp(day, label):
    assert 0 <= label <= 240
    total = (570 if label <= 120 else 660)+label
    return f"{day} {total//60:02d}:{total%60:02d}"


def intraday(s, marks, i, record):
    balances = np.zeros(241)
    balances[0] = s["initial"]
    qty = {c: np.zeros(241, dtype=np.int64) for c in set(s["opening"]) | set(s["targets"])}
    for code, n in s["opening"].items():
        qty[code][0] = n
    for o in s["orders"].values():
        filled = 0
        for key, deal in o["deals"].items():
            minute = int(key)
            assert o["start"] <= minute <= o["start"]+10 and marks[o["code"]]["traded"][i, minute]
            change = deal[0]*o["side"]
            qty[o["code"]][minute] += change
            balances[minute] -= change*deal[1]+deal[2]
            filled += deal[0]
        assert o["filled"] == o["final"] == filled
    cash = balances.cumsum()
    assert cash.min() >= -1e-5 and abs(cash[-1]-s["cash"]) < 1e-5
    nav = cash+sum(s["due"].values())
    for code, changes in qty.items():
        n = changes.cumsum()
        prices = marks[code]["price"][i]
        assert n.min() >= 0 and n[-1] == s["positions"].get(code, 0)
        assert np.all(prices[n > 0] > 0)
        nav += n*prices
    assert np.isfinite(nav).all() and abs(nav[-1]-record["nav"]) < 1e-5
    return nav


def drawdown(days, grids):
    assert len(days) == len(grids) and all(len(x) == 241 for x in grids)
    values = np.concatenate(([BASE], *grids))
    peak = np.maximum.accumulate(values)
    dd = (values/peak-1)*100
    low = int(dd.argmin())
    high = int(values[:low+1].argmax())
    def label(n):
        if not n:
            return "start"
        return stamp(days[(n-1)//241], (n-1) % 241)
    return dict(dd=float(dd[low]), peak=label(high), peak_nav=float(values[high]),
                trough=label(low), trough_nav=float(values[low]))


def use_refill(rule, move):
    assert rule in RULES
    return rule == "fixed" or (rule == "original" and move > 1e-12)


def run_one(desk, marks, event, names, rule, fills):
    start = event["start"]
    first = desk.days.index(start)
    m = desk.m
    state = dict(cash=BASE, positions={}, due={}, locks={})
    records = []
    grids = []
    raised = False
    for i in range(first, desk.days.index("20260728")+1):
        desk.current = i
        opened = desk.open(i, state)
        t = i-first
        if t < 12:
            if t == 3:
                move = float(m.close[i-3, 0]/m.bars[i-3, 30, 0, 3])
                for j in (i-2, i-1):
                    move *= float(m.close[j, 0]/m.reference[j, 0])
                move -= 1
                assert (move > 1e-12) == confirm(m, i)
                raised = use_refill(rule, move)
            opened[0].update(mode="dip", targets=names, refill=t == 3 and raised, exposure=1. if raised else .5)
            state = purchase(m, i, desk.index, *opened)
        else:
            state = liquidate(m, i, desk.index, *opened)
        r = mark(m, i, desk.index, state, start, "hold" if t < 12 else "exit")
        if rule == "original":
            desk.check(state, r)
        for key, o in sorted(state["orders"].items()):
            for label, deal in o["deals"].items():
                fills.append(dict(start=start, rule=rule, day=state["day"], order=key, code=o["code"],
                                  minute=int(label), qty=deal[0]*o["side"], price=deal[1], fee=deal[2]))
        grid = intraday(state, marks, i, r)
        r.update(rule=rule, minimum=float(grid.min()), maximum=float(grid.max()),
                 holdings=" ".join(c+"="+str(n) for c, n in sorted(state["positions"].items())))
        records.append(r)
        grids.append(grid)
        if t >= 12 and not state["positions"] and not state["due"]:
            break
    assert not state["positions"] and not state["due"] and not state["locks"]
    assert records[12]["day"] == event["expected"]
    cash = state["cash"]
    fees = sum(x["fees"] for x in records)
    assert abs(sum(x["sell"]-x["buy"]+x["dividend"] for x in records)-fees+BASE-cash) < 1e-5
    risk = drawdown([x["day"] for x in records], grids)
    close_dd = worst(records)*100
    assert risk["dd"] <= close_dd+1e-7
    if rule == "original":
        assert abs(cash-float(event["cash"])) < 1e-5 and abs(close_dd-float(event["close_dd"])) < 1e-7
    row = dict(start=start, rule=rule, recovery=move*100, confirmed=int(move > 1e-12), raised=int(raised),
               fourth=records[3]["day"], end=records[-1]["day"], buy_first=records[0]["buy"],
               before=records[2]["nav"], held_before=records[2]["stocks"], buy_fourth=records[3]["buy"],
               held_after=records[3]["stocks"], buy_later=sum(x["buy"] for x in records[4:]),
               fees=fees, cash=cash, pct=(cash/BASE-1)*100, close_dd=close_dd, **risk)
    return row, records, grids


def save(name, rows):
    with (OUT/(name+".csv")).open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rounded(r) for r in rows)


def pair(group):
    base = group["half"]
    actual = group["original"]
    add = group["fixed"]
    flag = actual["confirmed"]
    assert all(a["start"] == base["start"] and a["confirmed"] == flag for a in group.values())
    same = add if flag else base
    assert all(actual[k] == same[k] for k in actual if k != "rule")
    return dict(start=base["start"], confirmed=flag, recovery=base["recovery"], fourth=base["fourth"],
                buy_increase=add["buy_fourth"]+add["buy_later"]-base["buy_fourth"]-base["buy_later"],
                fee_increase=add["fees"]-base["fees"], half=base["pct"], original=actual["pct"],
                fixed=add["pct"], add_net=add["cash"]-base["cash"], add_pct=add["pct"]-base["pct"],
                vs_half=actual["cash"]-base["cash"], vs_fixed=actual["cash"]-add["cash"],
                dd_half=base["dd"], dd_original=actual["dd"], dd_fixed=add["dd"],
                deeper=base["dd"]-add["dd"])

def summarize(rows):
    result = []
    for mode in ("all", "yes", "no"):
        selected = [r for r in rows if mode == "all" or (mode == "yes") == bool(r["confirmed"])]
        for key in ("add_net", "vs_half", "vs_fixed"):
            values = sorted(r[key] for r in selected)
            result.append(dict(group=mode, field=key, n=len(values), positive=sum(x > 0 for x in values),
                               negative=sum(x < 0 for x in values), avg=mean(values), median=median(values),
                               omit_max=mean(values[:-1]), minimum=min(values), maximum=max(values),
                               gains=sum(x for x in values if x > 0), losses=sum(x for x in values if x < 0)))
    return result


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True)
    material = data()
    desk = material[0]
    events = [e for e in read("V306_rounds.csv") if e["mode"] == "dip"]
    assert len(events) == 19 and all(e["qualified"] == "1" for e in events)
    rows = []
    pairs = []
    timeline = []
    gaps = []
    fills = []
    for event in events:
        start = event["start"]
        selection = rank(desk.m, desk.days.index(start))
        names = selection[1][:5]
        assert selection[0] == "dip" and names == desk.calendar[start]["targets"].split()
        paths = {}
        for rule in RULES:
            try:
                trades = []
                paths[rule] = run_one(*material, event, names, rule, trades)
                fills.extend(trades)
            except ValueError as exc:
                if rule == "original" or not str(exc).startswith("申请用量额不符 "):
                    raise
                gaps.append(dict(start=start, day=desk.days[desk.current], rule=rule, error=str(exc)))
                continue
            rows.append(paths[rule][0])
            timeline.extend(paths[rule][1])
        for rule, path in paths.items():
            same = (rule == "fixed") == bool(paths["original"][0]["confirmed"])
            base = paths["original"][2]
            length = len(base) if same else 3
            assert np.array_equal(base[:length], path[2][:length])
        if len(paths) == 3:
            pairs.append(pair({k: v[0] for k, v in paths.items()}))
    assert desk.checked == {k for k in desk.details if desk.calendar[k[0]]["mode"] == "dip"}
    save("cases", rows)
    save("pairs", pairs)
    save("timeline", timeline)
    save("fills", fills)
    save("summary", summarize(pairs))
    if gaps:
        save("gaps", gaps)
    print("checked", len(desk.checked), "timeline", len(timeline), "pairs", len(pairs), "gaps", gaps)


if __name__ == "__main__":
    run()
