# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_afternoon257.py. Offline only. See V257.md."""
from decimal import Decimal
from hashlib import sha256
import json

import pandas as pd

from afternoon257 import DAY, OUT, STEPS, audit, symbols
from check_qmt253 import strategy
from counter_quote_core import limits, select
from observation_core import require

PROGRAM = "d61cbec8593102c45e7407d94d89c3b9d8e370676319382c1582e2f5cb11ed01"
PAIRS = [(34, 35, 37), (34, 36, 37), (35, 35, 37), (35, 36, 37), (36, 36, 37)]
FIELDS = ("close", "volume", "amount", "capacity", "buy", "sell")


def afternoon(record, minute, code, q):
    require(minute in (34, 35, 36) and record["date"] == DAY.replace("-", ""), "wrong afternoon")
    required = [str(1300+i) for i in (minute-1, minute)]
    rows = [line.split() for line in record["data"] if line[:4] in required]
    require([row[0] for row in rows] == required and all(len(r) == 4 for r in rows), "label gap or duplicate")
    require(all(r[2].isascii() and r[2].isdigit() and Decimal(r[3]).is_finite() and Decimal(r[3]) >= 0
                for r in rows), "invalid counters")
    ref = Decimal(record["prec"])
    px = Decimal(rows[1][1])
    volume = (int(rows[1][2])-int(rows[0][2]))*100
    amount = Decimal(rows[1][3])-Decimal(rows[0][3])
    require(px.is_finite() and ref.is_finite() and px > 0 and ref > 0 and volume >= 0 and amount >= 0,
            "invalid price or counter reversal")
    result = dict(close=px, ref=ref, volume=volume, amount=amount)
    if code == "510300":
        return result
    caps = limits(dict(reference=ref, close=px, volume=volume))
    quote = dict(ref=float(ref), close=float(px), volume=volume)
    require(q.limit_price(quote, 1) == float(caps["buy"]) and q.limit_price(quote, -1) == float(caps["sell"]),
            "native price differs")
    require(int(volume*.01)//100 == caps["lots"], "native participation differs")
    result.update(buy=caps["buy"], sell=caps["sell"], capacity=100*caps["lots"])
    return result


def difference(first, second):
    require(first["ref"] == second["ref"] and set(first) == set(second), "inconsistent reference or fields")
    return {key: int(first[key] != second[key]) for key in FIELDS if key in first}


def compare(evidence):
    q = strategy()
    names = symbols()
    stocks = []
    etf = []
    timing = []
    inputs = {}
    for received in STEPS:
        folder = OUT/str(received)
        entries = evidence[received]
        require([v["code"] for v in entries] == names, "different snapshot scopes")
        recorded = []
        next_seen = 0
        for row in entries:
            code = row["code"]
            raw = (folder/(code+".json")).read_bytes()
            require(sha256(raw).hexdigest() == row["sha256"], "unverified raw data")
            rec = select(json.loads(raw), code, DAY)
            labels = [line.split()[0] for line in rec["data"] if line[:2] == "13"]
            require(labels and labels == sorted(set(labels)), "missing or unordered afternoon labels")
            recorded.append(labels[-1])
            next_seen += int(str(1300+received+1) in labels)
            for label in range(34, min(received, 36)+1):
                inputs[received, label, code] = afternoon(rec, label, code, q)
        timing.append(dict(request=1300+received, start=min(v["start"] for v in entries),
                           end=max(v["end"] for v in entries), responses=len(entries),
                           first_last=min(recorded), last_last=max(recorded), next_seen=next_seen,
                           digest=(folder/"seal.txt").read_text()))
    for label, a, b in PAIRS:
        for c in names:
            first = inputs[a, label, c]
            second = inputs[b, label, c]
            changed = difference(first, second)
            item = dict(label=1300+label, earlier=1300+a, later=1300+b, code=c, **changed,
                        earlier_px=first["close"], later_px=second["close"], earlier_volume=first["volume"],
                        later_volume=second["volume"], earlier_amount=first["amount"], later_amount=second["amount"])
            if c != q.ETF:
                item.update(earlier_capacity=first["capacity"], later_capacity=second["capacity"])
                stocks.append(item)
            else:
                etf.append(item)
    return pd.DataFrame(stocks), pd.DataFrame(etf), pd.DataFrame(timing)


def aggregate(frame):
    keys = ["label", "earlier", "later"]
    expected = {(l+1300, a+1300, b+1300) for l, a, b in PAIRS}
    require(not frame.duplicated(keys+["code"]).any() and set(frame.groupby(keys).groups) == expected,
            "incomplete or duplicate comparison")
    for _, part in frame.groupby(keys):
        require(set(part.code) == set(symbols()[1:]), "wrong stock sample")
    result = frame.groupby(keys)[list(FIELDS)].sum().reset_index()
    result["changed"] = frame[list(FIELDS)].any(axis=1).groupby([frame[k] for k in keys]).sum().values
    return result


def run():
    meta = json.loads((OUT/"plan.json").read_bytes())
    require(meta["program"] == PROGRAM, "unexpected program")
    evidence = audit()
    reports = compare(evidence)
    detail = reports[0]
    summary = aggregate(detail)
    require(audit() == evidence, "archive changed during audit")
    for name, data in [("summary", summary), ("fund", reports[1]), ("timing", reports[2]), ("detail", detail)]:
        data.to_csv(OUT/(name+".csv"), index=False)
    print(reports[2].to_string(index=False))
    print(summary.to_string(index=False))
    print(reports[1].to_string(index=False))
    print(detail[(detail.label == 1335) & (detail.capacity == 1)].to_string(index=False))


if __name__ == "__main__":
    run()
