# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_pairs272.py. Offline paired public quotes. See V272.md."""
from hashlib import sha256
import json

import pandas as pd

from check_public270 import AFTERNOON, HASHES, PROBES, manifest
from check_qmt253 import strategy
from main_data import ROOT
from observation_core import require
from public_book_core import decode, positive_price, read_one
from review271 import compare


OUT = ROOT/"v272"
PAIRS = [(1007, 1008, 1009), (1334, 1335, 1336), (1335, 1336, 1337)]


def inputs(clock):
    if clock < 1200:
        day = "2026-12-28"
        key = {1008: 38, 1009: 39}[clock]
        folder = ROOT/"v203"/day/str(key)
        meta = (folder/"record.json").read_bytes()
        require(sha256(meta).hexdigest() == PROBES[key], "unverified probe")
        record = json.loads(meta)
        scope = record["context"]["scope"]
        require(scope["mode"] == "cash" and scope["diagnostic"] and not scope["targets"], "unexpected scope")
        return day, folder, "_minute.json", manifest(folder, record["manifest"]), scope["groups"]
    day = "2026-12-29"
    folder = AFTERNOON/str(clock-1300)
    meta = (folder/"requests.json").read_bytes()
    require(sha256(meta).hexdigest() == HASHES[clock-1300], "unverified afternoon")
    return day, folder, ".json", json.loads(meta), None


def batch(q, clock, label):
    source = inputs(clock)
    day = source[0]
    folder = source[1]
    suffix = source[2]
    rows = {}
    ticks = {}
    values = {}
    for request in source[3]:
        code = request["code"]
        if code == "510300":
            continue
        require(code in q.STOCKS and code not in rows, "unexpected code or duplicate")
        row = read_one(q, folder, request, code, day, clock, label, suffix)
        rows[code] = row
        if row["status"] == "invalid":
            continue
        blob = (folder/(code+suffix)).read_bytes()
        require(sha256(blob).hexdigest() == request["sha256"], "changed while reading")
        point = decode(json.loads(blob), code, day, label)
        values[code] = point[0]
        ticks[code] = point[1]
    require(len(rows) == (9 if clock < 1200 else 19), "incomplete")
    return dict(rows=rows, ticks=ticks, values=values, groups=source[4])


def coverage(side, limit, lots, tick):
    names = ("ask", "bid") if side == 1 else ("bid", "ask")
    prices = [positive_price(x, True) for x in tick[names[0]+"Price"]]
    sizes = tick[names[0]+"Vol"]
    fallback = tick["lastPrice"] if tick["volume"] else tick["lastClose"]
    base = prices[0] or positive_price(tick[names[1]+"Price"][0] or fallback)
    edge = max(base+10, (base*102+50)//100) if side == 1 else max(1, min(base-10, (base*98+50)//100))
    margin = side*(edge-limit)
    total = 0
    level = 0
    for i, price in enumerate(prices):
        if not price or side*(price-limit) > 0:
            break
        total += sizes[i]
        if 0 < lots <= total and not level:
            level = i+1
    if lots == 0:
        status = "zero"
    elif margin < 0:
        status = "outside"
    elif not prices[0]:
        status = "empty"
    elif not total:
        status = "unreachable"
    else:
        status = "ok" if total >= lots else "short"
    return dict(status=status, depth=total, margin=margin, first=bool(status == "ok" and level == 1))


def evaluate(first, second, label):
    pairs = compare(first, second)
    rows = []
    for code, match in pairs.items():
        item = dict(label=label, code=code, status=match["status"])
        rows.append(item)
        if match["status"] != "ok":
            continue
        a = first["values"][code]
        b = second["values"][code]
        if any(a[k] != b[k] for k in ["reference", "close", "volume", "turnover"]):
            item["status"] = "revised"
            continue
        item["lots"] = match["lots"]
        if not match["lots"]:
            item["status"] = "zero"
        for name in ("buy", "sell"):
            side = 1 if name == "buy" else -1
            for t, group in enumerate((first, second)):
                rec = coverage(side, match[name]["limit"], match["lots"], group["ticks"][code])
                require(rec["depth"] == match[name]["depth"][t] and rec["margin"] == match[name]["margin"][t]
                        and (rec["status"] == "ok") == match[name]["enough"][t], "inconsistent calculation")
                for field, value in rec.items():
                    item[f"{name}_{t}_{field}"] = value
    return rows


def stats(rows):
    valid = [r for r in rows if r["status"] == "ok"]
    data = dict(n=len(rows), positive=len(valid))
    for reason in ("untimed", "reference_changed", "revised", "zero"):
        data[reason] = sum(r["status"] == reason for r in rows)
    for name in ["buy", "sell"]:
        sub = [r for r in valid if r[name+"_0_status"] == "ok"]
        data[name+"_start"] = len(sub)
        for state in ["outside", "empty", "unreachable", "short", "ok"]:
            data[name+"_"+state] = sum(r[name+"_1_status"] == state for r in sub)
        for key in ["depth", "margin", "first"]:
            data[name+"_"+key+"_change"] = sum(r[name+"_0_"+key] != r[name+"_1_"+key] for r in sub)
        data[name+"_level1_lost"] = sum(r[name+"_0_first"] and not r[name+"_1_first"] for r in sub)
        data[name+"_level1_gain"] = sum(not r[name+"_0_first"] and r[name+"_1_first"] for r in sub)
    return data


def conditional_case(q, name, first, second, rows):
    names = first["groups"][name]
    require(len(names) == len(set(names)) == 5, "incomplete conditional group")
    quotes = {}
    for code in names:
        v = first["values"][code]
        quotes[code] = dict(close=float(v["close"]), volume=v["volume"], ref=float(v["reference"]))
    state = dict(day="20261228", mode=name, targets=names, opening={}, positions={}, orders={}, exhausted=[],
                 exposure=.5 if name == "dip" else 1., last=39, budget=None, refill=False, halt="",
                 refs={c: v["ref"] for c, v in quotes.items()})
    requests = q.propose(state, 41, quotes, 50000., {})
    good = {r["code"] for r in rows if r["status"] == "ok"}
    pairs = []
    lost = []
    for order in requests:
        code = order["code"]
        if code not in good:
            continue
        limit = positive_price(order["limit"])
        lots = order["qty"]//100
        require(0 < lots <= first["rows"][code]["lots"] and limit == first["rows"][code]["buy_limit"],
                "different calculation")
        pairs.append([coverage(1, limit, lots, data["ticks"][code]) for data in [first, second]])
        if pairs[-1][0]["first"] and not pairs[-1][1]["first"]:
            lost.append(code)
    return dict(mode=name, slots=len(names), positive=len(requests), checked=len(pairs),
                first_level=sum(x[0]["first"] for x in pairs), full=sum(x[0]["status"] == "ok" for x in pairs),
                later_first_level=sum(x[1]["first"] for x in pairs), later=sum(x[1]["status"] == "ok" for x in pairs),
                first_level_lost=" ".join(lost))


def run():
    q = strategy()
    require(q.MODE == "OBSERVE" and not q.ACCOUNT, "observation only")
    OUT.mkdir(exist_ok=True, parents=True)
    combined = []
    summary = []
    conditional = []
    for label, a, b in PAIRS:
        first = batch(q, a, label)
        second = batch(q, b, label)
        rows = evaluate(first, second, label)
        combined.extend(rows)
        summary.append(dict(label=str(label), **stats(rows)))
        if label == 1007:
            require(first["groups"] == second["groups"], "conditional targets changed")
            # Both snapshots are offline diagnostic cases, using the original frozen V203 groups.
            for name in ["dip", "jump"]:
                conditional.append(conditional_case(q, name, first, second, rows))
    require(len(combined) == 47, "wrong sample count")
    summary.append(dict(label="all", **stats(combined)))
    table = pd.DataFrame(summary)
    cases = pd.DataFrame(conditional)
    pd.DataFrame(combined).convert_dtypes().to_csv(OUT/"study.csv", index=False)
    table.to_csv(OUT/"pairs.csv", index=False)
    cases.to_csv(OUT/"conditions.csv", index=False)
    print(table.to_string(index=False))
    print(cases.to_string(index=False))
    print("lost", [(x["label"], x["code"], n, x[n+"_1_status"])
                   for x in combined if x["status"] == "ok" for n in ("buy", "sell")
                   if x[n+"_0_status"] == "ok" and x[n+"_1_status"] != "ok"])


if __name__ == "__main__":
    run()
