# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_stress314.py。V314.md。核验本机压缩账、原始行情与执行条件。
# 不调用压力撮合函数，逐申请用十进制费用及当时可见的交易量核对后续每根、日账和权益。
import csv
from decimal import Decimal as D
import json
from zipfile import ZipFile

from check_native302 import markets, read
from main_data import ROOT
from paired_pool307 import listing


OUT = ROOT/"v314"
NAMES = ("base", "minimum", "impact", "delay", "half", "limit", "lost", "joint")


def near(a, b):
    assert abs(float(a)-float(b)) < 1e-5, (a, b)


def rate(value, day, sell, case):
    if not value:
        return D(0)
    commission = D(10 if case in ("minimum", "joint") else 5)
    charge = D("0.00252") if case in ("impact", "joint") else D("0.00152")
    stamp = D("0.001" if day < "20230828" else "0.0005") if sell else D(0)
    return max(commission, value*D("0.0003"))+value*(charge+stamp)


def examine(o, case, bars, ref, day, first, buy_at=41):
    start = o["start"]
    side = o["side"]
    sell = side < 0
    qty = o["qty"]
    divisor = 200 if case in ("half", "joint") else 100
    delayed = case in ("delay", "joint")
    strict = case in ("limit", "joint")
    lost = first and case in ("lost", "joint")
    assert o["lost"] is lost and side in (-1, 1)
    assert (40 <= start <= 99) if sell else (buy_at <= start < buy_at+20)
    quote = bars[start-2]
    assert type(qty) is int and 0 < qty <= int(quote[4]/divisor)
    assert sell or qty % 100 == 0
    raw = D(str(quote[3]))
    previous = D(str(ref))
    if sell:
        limit = max(raw*99, previous*D("90.5")).to_integral_value(rounding="ROUND_CEILING")
    else:
        limit = min(raw*101, previous*D("109.5")).to_integral_value(rounding="ROUND_FLOOR")
    near(o["limit"], limit/100)
    gross = D(0)
    paid = D(0)
    filled = 0
    labels = []
    for t in range(start, start+11):
        bar = bars[t]
        volume = int(bar[4]/divisor)
        remaining = qty-filled
        n = remaining if remaining <= volume else (volume//100)*100
        move = bar[3]/ref-1
        price = bar[2] if sell else bar[1]
        avoid = bar[1] == bar[2] and (strict or abs(move) > .045)
        if not n or lost or (delayed and t == start) or avoid or (strict and side*move >= .093):
            continue
        if not (bar[2]-.011 <= bar[5]/bar[4] <= bar[1]+.011):
            continue
        if (price-float(limit)/100)*side > 1e-9:
            continue
        gross += n*D(str(price))
        fee = rate(gross, day, sell, case)
        deal = o["deals"][str(t)]
        assert deal[0] == n
        near(deal[1], price)
        near(deal[2], fee-paid)
        paid = fee
        filled += n
        labels.append(str(t))
        if filled == qty:
            break
    assert set(labels) == set(o["deals"]) and filled == o["filled"] == o["final"]
    assert o["last"] == t and o["closed"] == t+2
    near(gross, o["gross"])
    near(paid, o["fees"])
    return gross, paid, filled, len(labels)


def balances(estimate, actual):
    assert set(estimate) == set(actual)
    for c, value in estimate.items():
        near(value, actual[c])


def audit(tape, r, ref, m, days, iso, index):
    case = r["scenario"]
    principal = int(r["cash"])
    start = days.index(r["start"])
    length = 12 if r["mode"] == "dip" else 3
    assert r["mode"] == ref["mode"] and len(tape) >= length+1
    shares = {}
    locked = {}
    due = {}
    balance = D(principal)
    costs = D(0)
    counts = dict(orders=0, fills=0, actions=0, sold=0, lost=0, no_fill=0, partial=0)
    for offset, s in enumerate(tape):
        i = start+offset
        day = days[i]
        assert s["day"] == day
        assert s["targets"] == (ref["names"].split() if offset < length else [])
        assert s["mode"] == (ref["mode"] if offset < length else "cash")
        if offset == 3 and length == 12:
            recovery = m.close[i-3, 0]/m.bars[i-3, 30, 0, 3]
            for k in (i-2, i-1):
                recovery *= m.close[k, 0]/m.reference[k, 0]
            assert s["refill"] is bool(recovery > 1+1e-12)
        else:
            assert not s.get("refill")
        locked = {c: v for c, v in locked.items() if v[0] > day}
        actions = set()
        for c, total in list(shares.items()):
            j = index[c]
            factor = float(m.split[i, j])
            dividend = D(str(m.div[i, j]))*total
            if factor == 1 and not dividend:
                near(m.reference[i, j], m.close[i-1, j])
                continue
            record = s["actions"][c]
            assert record[0] == total
            near(record[1], m.reference[i, j])
            near(record[4], dividend)
            actions.add(c)
            counts["actions"] += 1
            if factor != 1:
                approved = listing(c, iso[i], factor, total, iso)
                available = approved[0].replace("-", "")
                assert record[2] == approved[1] and record[3] == available
                shares[c] += approved[1]
                if available > day and approved[1]:
                    locked[c] = [available, approved[1]]
            else:
                assert not record[2]
            if dividend:
                pay = days[i+5]
                assert record[5] == pay
                due[pay] = due.get(pay, D(0))+dividend
        balance += due.pop(day, D(0))
        assert shares == s["opening"] and actions == set(s["actions"]) and locked == s["locks"]
        balances(due, s["due"])
        near(balance, s["initial"])
        sellable = {c: total-locked.get(c, ["", 0])[1] for c, total in shares.items()}
        latest = {}
        for key, o in sorted(s["orders"].items(), key=lambda kv: (kv[1]["start"], kv[1]["code"])):
            c = o["code"]
            j = index[c]
            sell = o["side"] == -1
            assert sell == (offset >= length) and c in (s["opening"] if sell else s["targets"])
            assert key == "I"+day+str(o["start"])+c and latest.get(c, 0) <= o["start"]
            if sell:
                assert o["qty"] <= sellable[c]
            else:
                assert c not in s["opening"] or s["refill"]
            amounts = examine(o, case, m.bars[i, :, j], m.reference[i, j], day, c not in latest)
            latest[c] = o["closed"]
            balance -= amounts[0]*o["side"]+amounts[1]
            costs += amounts[1]
            counts["orders"] += 1
            counts["fills"] += amounts[3]
            counts["sold"] += int(sell)
            counts["no_fill"] += int(not amounts[2])
            counts["partial"] += int(0 < amounts[2] < o["qty"])
            counts["lost"] += int(o["lost"])
            if amounts[2]:
                shares[c] = shares.get(c, 0)+amounts[2]*o["side"]
                if sell:
                    sellable[c] -= amounts[2]
                    assert sellable[c] >= 0
                if not shares[c]:
                    del shares[c]
            assert balance >= D("-0.00001")
        assert sellable == s["free"] and shares == s["positions"]
        near(balance, s["cash"])
        settled = offset >= length and not shares and not locked and not due
        if settled:
            assert offset == len(tape)-1
    assert day == r["end"] and settled == bool(int(r["settled"]))
    if settled:
        near(balance-principal, r["net"])
    near(costs, r["fees"])
    for k in ("orders", "fills", "lost", "no_fill", "partial"):
        assert counts[k] == int(r[k])
    return counts


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    m = markets()[0]
    days = m.days.strftime("%Y%m%d").tolist()
    iso = m.days.strftime("%Y-%m-%d").tolist()
    index = {c: j for j, c in enumerate(m.codes)}
    baseline = {r["start"]: r for r in read("V312_rounds.csv")
                if r["start"] == r["first"] and r["history"]=="full" and r["cents"]=="3000000"}
    with (OUT/"paths.csv").open(encoding="utf8") as stream:
        rows = list(csv.DictReader(stream))
    pending = {(day, str(c), k) for day in baseline for c in (30000, 50000) for k in NAMES}
    result = {}
    with ZipFile(OUT/"states.zip") as archive:
        assert len(pending) == len(rows) == len(archive.namelist()) == 656
        for r in rows:
            key = (r["start"], r["cash"], r["scenario"])
            pending.remove(key)
            raw = archive.read("_".join(key)+".json")
            tape = json.loads(raw)
            counts = audit(tape, r, baseline[key[0]], m, days, iso, index)
            totals = result.setdefault(key[1:], dict(cash=key[1], scenario=key[2], paths=0, days=0))
            totals["paths"] += 1
            totals["days"] += len(tape)
            for name, n in counts.items():
                totals[name] = totals.get(name, 0)+n
    assert not pending
    with (OUT/"checked.csv").open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, list(next(iter(result.values()))), lineterminator="\n")
        writer.writeheader()
        writer.writerows(result.values())
    print({k: sum(r[k] for r in result.values()) for k in ("paths", "days", "orders", "fills", "actions")})


if __name__ == "__main__":
    run()
