# -*- coding: utf-8 -*-
# python Stragety/Impulse/market335.py  见V335.md。只读九月105股五分钟和日线，另核对现金权益。
# 急涨日较早十日复权强度排名，十点资格，三日后估值。仅作诊断，无模拟下单。
import csv
from hashlib import sha256
from io import StringIO
import json
from math import prod
from statistics import median

from daily321 import EVENT, events
from inputs318 import universe
from main_data import ROOT
from paired_pool307 import read
from ranges334 import FIRST, mapping, raw_five, sha_file, window
from reference331 import DIGEST, SOURCE, check_day, save


OUT = ROOT/"v335"
FUND = "510300"
CASH = {"600584": .05, "600660": 1., "000001": .249, "000538": 1.038}


def eligible(price, ref, volume, amounts):
    assert len(amounts) == 20 and ref > 0
    return 3 < price < 90 and volume > 0 and abs(price/ref-1) < .093 and median(amounts) >= 1e8


def validate(codes, dates):
    meta = {r["date"]: r for r in json.loads(sha_file(SOURCE/"source_manifest.json", DIGEST))}
    days = {}
    keys = mapping(codes)
    for date in dates:
        item = meta[date]
        raw = (ROOT/item["path"]).read_bytes()
        fields = check_day(date, raw, item["sha256"], mapping(codes))
        amounts = {r["code"][3:]: float(r["amount"] or 0) for r in csv.DictReader(StringIO(raw.decode("utf-8-sig")))
                   if r["code"].encode() in keys}
        assert len(fields) == len(amounts) == 105
        days[date] = {c: (*fields[c], amounts[c]) for c in codes}
    assert sha256(EVENT.read_bytes()).hexdigest() == "fe4a712240ed6b430c9bb2d0299b6bf18a6575d0cde0dc8c830665c75a5efa98"
    cash = {(c, date): round(v, 5) for (c, date), v in events(codes).items() if FIRST < date <= dates[-1]}
    assert cash == {(c, "2026-09-24"): v for c, v in CASH.items()}
    for i in range(21, len(dates)):
        for c in codes:
            prev = days[dates[i-1]][c][1]
            assert abs(prev-days[dates[i]][c][2]-cash.get((c, dates[i]), 0)) <= .0051
    return days


def source():
    codes = universe()[1:]
    calendar = [r["day"] for r in read("V326_directions.csv")]
    i = calendar.index(FIRST)
    assert i >= 20
    dates = calendar[i-20:i+4]
    assert len(dates) == 24 and dates[23] == "2026-09-28"
    data = validate(codes, dates)
    five = raw_five({c: set(dates[20:]) for c in codes+[FUND]})
    issues = []
    for date in dates[20:]:
        for c in codes:
            bars = five[date, c]
            traded, close, ref, amount = data[date][c]
            assert traded and sorted(bars) == list(range(5, 241, 5)), (date, c)
            assert abs(close-bars[240][3]) <= .010001 and amount > 0
            assert abs(sum(b[5] for b in bars.values())/amount-1) < .01
            for label, b in bars.items():
                if not b[4] or not b[2]-.011 <= b[5]/b[4] <= b[1]+.011:
                    issues.append((date, c, label))
    for date in dates[20:]:
        bars = five[date, FUND]
        assert sorted(bars) == list(range(5, 241, 5))
        close = next(float(r["close"])/1000 for r in read("V326_directions.csv") if r["day"] == date)
        assert abs(close-bars[240][3]) <= .001001
    ten = five[FIRST, FUND][30]
    assert ten[4] > 0 and ten[3]/4.532 > 1.025 and ten[3]/4.624 >= .96
    scores = {}
    for c in codes:
        bar = five[FIRST, c][30]
        if not eligible(bar[3], data[FIRST][c][2], bar[4], [data[d][c][3] for d in dates[:20]]):
            continue
        scores[c] = [data[d][c][1]/data[d][c][2] for d in dates[:10]]
    ordered = sorted(scores, key=lambda c: (-prod(scores[c]), c))
    expected = next(r for r in read("V328_pools.csv") if r["day"] == FIRST and r["skip"] == "0")
    assert ordered[:5] == expected["must"].split()
    return dates[20:], five, scores, ordered, issues


def observed(dates, five, c):
    first = dates[0]
    last = dates[-1]
    buy = window(five[first, c], 1)
    sell = window(five[last, c], -1)
    income = .8*CASH.get(c, 0)
    start = five[first, c][45]
    end = five[last, c][40]
    assert start[4] and end[4]
    worst = 100*((sell[0]+income)/buy[1]-1)
    best = 100*((sell[1]+income)/buy[0]-1)
    value = 100*((end[3]+income)/start[3]-1)
    assert worst-1e-8 <= value <= best+1e-8
    return value, worst, best


def september():
    dates, five, scores, ordered, issues = source()
    rows = []
    for place, c in enumerate([FUND]+ordered):
        value, worst, best = observed(dates, five, c)
        flags = [d+"_"+str(t) for d, code, t in issues if c == code]
        rows.append(dict(day=FIRST, code=c, rank=place, net_cash=.8*CASH.get(c, 0),
                         pct=round(value, 8), worst=round(worst, 8), best=round(best, 8),
                         warnings=" ".join(flags)))
    return rows, issues


if __name__ == "__main__":
    records, exceptions = september()
    save("september", records, OUT)
    print("eligible", len(records)-1, "raw exceptions", exceptions)
