# -*- coding: utf-8 -*-
# python Stragety/Impulse/pulse326.py  只读2026年存档。先运行grab326.py，复现见V326.md。
# 510300十日跌超4%优先，三日涨超2.5%其次。半小时收盘只检查方向和计时，不作为分钟，不交易。
from collections import Counter
from hashlib import file_digest
from hashlib import sha256
import json
from zipfile import ZipFile

import numpy as np
import pandas as pd

from clock323 import FUND
from clock323 import check_fund
import daily321 as daily
from gap320 import DAY_HASH
from gap320 import SOURCE_DAY
from gap320 import native
from grab326 import BASE
from grab326 import ETF
from grab326 import read
import main_data


OUT = BASE/"v326"
LABELS = ["10:00", "10:30", "11:00", "11:30", "13:30", "14:00", "14:30", "15:00"]
FIRST = "2026-08-07"
END = "2026-12-31"
PERIODS = [("full", FIRST, END), ("autumn", "2026-09-01", "2026-11-30")]
HOLD = {"dip": 12, "jump": 3}


def tick(amount):
    value = float(amount)*1000
    assert value > 0 and abs(value-round(value)) < .00001
    return round(value)


def quote(row):
    prices = [tick(row[k]) for k in ("open", "close", "high", "low")]
    assert 0 < prices[3] <= min(prices[:2]) <= max(prices[:2]) <= prices[2]
    assert all(np.isfinite(float(row[k])) and float(row[k]) >= 0 for k in ("amount", "volume"))
    return prices


def history():
    if not __debug__:
        raise RuntimeError("请勿关闭断言")
    with daily.DAY.open("rb") as stream:
        assert file_digest(stream, "sha256").hexdigest() == "c1727393596f056acfae1614e4a32a64abf27346373372b78dc321c1f956ad0f"
    with ZipFile(daily.DAY) as z:
        raw = daily.official(z, ETF)
    body = SOURCE_DAY.read_bytes()
    assert sha256(body).hexdigest() == DAY_HASH
    tx = json.loads(body[body.index(b"{"):].rstrip(b"; \r\n"))["data"]["sh510300"]["day"]
    valid = [r for r in tx if "2026-01-01" <= r[0] <= END]
    assert len(raw) == 242 and list(raw) == [r[0] for r in valid]
    result = {}
    for r in valid:
        bar = raw[r[0]]
        rates = [int(bar[k]) for k in ("open", "close", "high", "low")]
        assert rates == [tick(v) for v in r[1:5]]
        assert rates[3] <= min(rates[:2]) <= max(rates[:2]) <= rates[2] and bar["volume"] > 0
        result[r[0]] = dict(close=rates[1], high=rates[2], low=rates[3])
    check_fund("2026-07-01")
    return result


def compare_inputs(book):
    source = read(ETF, OUT/"raw")
    rows = source[0]
    assert source[1]["sha256"] == "940be2a63756b2c37c26e82e84beb5ba6dd3abca201942f55ac190ca256d514c"
    assert [r["day"] for r in rows] == [d+" "+t+":00" for d in book for t in LABELS]
    ticks = [quote(r) for r in rows]
    assert all(float(r["volume"]) > 0 and float(r["amount"]) > 0 for r in rows)
    view = pd.read_parquet(FUND, filters=[("timestamp", ">=", pd.Timestamp("2026-01-01")),
                                        ("timestamp", "<", pd.Timestamp("2026-08-21"))]).set_index("timestamp")
    dates = [day for day in book if day <= "2026-08-20"]
    index = pd.DatetimeIndex(dates).repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691, 781:901], len(dates)), unit="m")
    block = main_data.check(view, ETF, index)
    assert len(dates) == 153 and min(block[:, 30, 4]) > 0
    original = {d: tick(block[i, 30, 3]) for i, d in enumerate(dates)}
    assert all(tick(block[i, -1, 3]) == book[d]["close"] for i, d in enumerate(dates))
    dec = (BASE/"sh510300.json").read_bytes()
    assert sha256(dec).hexdigest() == "933282167e0672185fa4270f12bd2473cbde1fd3183fa4da08fb2633a99d2c59"
    stored = [r for r in json.loads(dec) if r["day"][11:] == "10:00:00"]
    assert [r["day"][:10] for r in stored] == [d for d in book if "2026-12-09" <= d <= "2026-12-18"]
    assert all(float(r["volume"]) > 0 for r in stored)
    later = {r["day"][:10]: quote(r)[1] for r in stored}
    for i, day in enumerate(book):
        current = book[day]
        ten = ticks[i*8][1]
        close = ticks[i*8+7][1]
        assert current["low"] <= ten <= current["high"]
        current["ten"] = ten
        current["close_error"] = close-current["close"]
        current["minute"] = original.get(day, later.get(day))
        current["origin"] = "hf" if day in original else "sina" if day in later else ""
        current["ten_error"] = ten-current["minute"] if current["minute"] is not None else None
    return source[1]


def identify(price, long_ref, short_ref):
    if price*100 < long_ref*96:
        return "dip"
    if price*1000 > short_ref*1025:
        return "jump"
    return "cash"


def choices(low, high, long_ref, short_ref):
    assert 0 < low <= high
    return sorted({identify(p, long_ref, short_ref) for p in range(low, high+1)})


def classify(book):
    days = list(book)
    q = native()
    margin = max([1]+[abs(r["ten_error"]) for r in book.values() if r["ten_error"] is not None])
    for i in range(days.index(FIRST)-11, len(days)):
        r = book[days[i]]
        assert days[i-10] > "2026-01-19"
        long_ref = book[days[i-10]]["close"]
        short_ref = book[days[i-3]]["close"]
        ratios = [book[days[j]]["close"]/book[days[j-1]]["close"] for j in range(i-9, i)]
        price = r["ten"]
        change = price/book[days[i-1]]["close"]
        long_move = q.product(ratios)*change-1
        short_move = q.product(ratios[-2:])*change-1
        code = "dip" if long_move < -.04 else "jump" if short_move > .025 else "cash"
        point = identify(price, long_ref, short_ref)
        assert abs(price/long_ref-1-long_move) < 1e-12 and abs(price/short_ref-1-short_move) < 1e-12
        ranges = choices(r["low"], r["high"], long_ref, short_ref)
        if r["close_error"] or code != point:
            spread = ranges
        else:
            spread = choices(max(r["low"], price-margin), min(r["high"], price+margin), long_ref, short_ref)
        r.update(long_ref=long_ref, short_ref=short_ref, move10=round(long_move*100, 6),
                 move3=round(short_move*100, 6), nominal=point, machine=code, margin=margin,
                 band=" ".join(spread), bounds=" ".join(ranges))
    assert book["2026-10-28"]["bounds"] == "cash"
    assert book[FIRST]["nominal"] == "cash"


def warm(book, first, q):
    days = list(book)
    i = days.index(first)
    past = days[i-20:i]
    bars = [[book[days[j]]["close"]/1000, book[days[j-1]]["close"]/1000] for j in range(i-20, i)]
    bounds = [(book[d]["low"]/1000, book[d]["high"]/1000) for d in past[-11:]]
    seed = q.clock_seed([d.replace("-", "") for d in past], bars, bounds, dict(status="not_read"))
    assert seed[0] == "daily"
    return seed[1]


def update(state, options, q):
    waiting = set()
    hits = set()
    for before, first in state:
        for trigger in options:
            after = tuple(q.shift_clock(list(before), trigger))
            enter = before == (0,) and trigger != "cash"
            hits.add(trigger if enter else "-")
            waiting.add((after, first or (trigger if enter else "")))
    return waiting, hits


def trace(book, period, key):
    tag = period[0]
    first = period[1]
    days = [d for d in book if first <= d <= period[2]]
    q = native()
    before = warm(book, first, q)
    # Track the entire set of possible starting counters for each price history.
    state = {(tuple(before), "")}
    firsts = set()
    detail = []
    for i, day in enumerate(days):
        r = book[day]
        choices_now = r[key].split()
        old = state
        changed = update(old, choices_now, q)
        state = changed[0]
        hits = changed[1]
        entry = {s for s in choices_now if s != "cash" and ((0,), "") in old}
        for mode in entry:
            firsts.add(day+"_"+mode)
        ends = [days[i+HOLD[s]] if i+HOLD[s] < len(days) else "outside"
                for s in sorted(hits-{"-"})]
        detail.append(dict(period=tag, basis=key, day=day, values=" ".join(choices_now),
                           prior=" ".join(map(str, sorted({x for counters, f in old for x in counters}))),
                           histories=len(old), enter=" ".join(sorted(hits)), first=" ".join(sorted(entry)),
                           expiry=" ".join(ends)))
    if any(not f for counters, f in state):
        firsts.add("none")
    summary = dict(period=tag, basis=key, days=len(days), seed=" ".join(map(str, before)),
                   ambiguous=sum(len(r["values"].split()) > 1 for r in detail),
                   dip=sum(r["values"] == "dip" for r in detail), jump=sum(r["values"] == "jump" for r in detail),
                   definite=sum(r["enter"] in HOLD for r in detail), possible=sum(r["enter"] != "-" for r in detail),
                   outside=sum("outside" in r["expiry"] for r in detail), first=" ".join(sorted(firsts)))
    return detail, summary


def main():
    book = history()
    meta = compare_inputs(book)
    classify(book)
    daily.save("source", [meta], OUT)
    daily.save("coverage", [dict(day=day, **{k: r[k] for k in
               ("origin", "minute", "ten", "ten_error", "close", "close_error")}) for day, r in book.items()], OUT)
    daily.save("directions", [dict(day=day, **r) for day, r in book.items() if day >= FIRST], OUT)
    rows = []
    summaries = []
    for period in PERIODS:
        for key in ("nominal", "band", "bounds"):
            item = trace(book, period, key)
            rows.extend(item[0])
            summaries.append(item[1])
    daily.save("paths", rows, OUT)
    daily.save("summary", summaries, OUT)
    print("ticks", Counter(r["ten_error"] for r in book.values() if r["origin"] == "hf"))
    for summary in summaries:
        print(summary["period"], summary["basis"], summary["ambiguous"], summary["definite"],
              summary["possible"], summary["first"][:100])


if __name__ == "__main__":
    main()
