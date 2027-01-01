# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_continuous315.py。V315.md。本地逐笔复查，不连接行情或交易。
# 独立用V302日期快照重算信号、按日数推进时钟。逐分钟重建持仓、权益、金额及比例回撤。
import csv
from decimal import Decimal as D
import json
from zipfile import ZipFile

import numpy as np

from check_native302 import model
from check_stress314 import balances, examine, near, NAMES
from main_data import ROOT
from paired_pool307 import listing
from trial_cash310 import market


OUT = ROOT/"v315"


def signals(native, days, start, n):
    result = {}
    with ZipFile(ROOT/"v302"/"20220104_original.zip") as z:
        for i in range(start, start+n):
            day = days[i]
            s = json.loads(z.read(day+".json"))
            assert s["dates"] == days[i-20:i] and s["day"] == day
            q = native.new_day(None, day, s["dates"], s["prior"], s["snapshot"], {})
            assert s["clock"]["potential"] == q["mode"]
            result[i] = (q["mode"], q["targets"])
    return result


def check_signal(s, i, arm, ready, active, ref, m):
    expected = ""
    assert ref[i][0] == s["trigger"]
    if i >= ready:
        active = None
        if s["trigger"] == "dip" or (s["trigger"] == "jump" and arm == "both"):
            expected = s["trigger"]
            active = i
            ready = i+(12 if expected == "dip" else 3)
        elif s["trigger"] == "jump" and arm == "wait":
            expected = "skip"
            ready = i+3
    assert s["event"] == expected and s["left"] == max(ready-1-i, 0)
    assert s["blocked"] == (active is None and ready > i)
    assert s["mode"] == (ref[active][0] if active is not None else "cash")
    assert s["targets"] == (ref[active][1] if active is not None else [])
    confirmed = False
    if s["mode"] == "dip" and i-active >= 3:
        growth = m.close[active, 0]/m.bars[active, 30, 0, 3]
        for j in [active+1, active+2]:
            growth *= m.close[j, 0]/m.reference[j, 0]
        confirmed = bool(growth-1 > 1e-12)
    assert s["confirmed"] is confirmed and s["exposure"] == (.5 if s["mode"] == "dip" and not confirmed else 1.)
    assert s["refill"] is bool(confirmed and i == active+3 and not set(s["opening"])-set(s["targets"]))
    return ready, active


def intraday(s, marks, i):
    balance = np.full(241, s["initial"]+sum(s["due"].values()), dtype=float)
    pos = {c: np.full(241, n, dtype=int) for c, n in s["opening"].items()}
    for o in s["orders"].values():
        if o["code"] not in pos:
            pos[o["code"]] = np.zeros(241, dtype=int)
        for minute, deal in o["deals"].items():
            t = int(minute)
            change = deal[0]*o["side"]
            balance[t:] -= change*deal[1]+deal[2]
            pos[o["code"]][t:] += change
    near(balance[-1], s["cash"]+sum(s["due"].values()))
    assert np.min(balance) >= sum(s["due"].values())-1e-5
    for code, grid in sorted(pos.items()):
        assert np.min(grid) >= 0 and grid[-1] == s["positions"].get(code, 0)
        balance += grid*marks[code]["price"][i]
    near(balance[-1], s["nav"])
    return balance


def inspect(r, tape, desk, marks, ref):
    case = r["scenario"]
    arm = r["arm"]
    start = desk.days.index(r["start"])
    days = desk.days
    iso = desk.iso
    index = desk.index
    m = desk.m
    ready = start
    active = None
    principal = int(r["cash"])
    balance = D(principal)
    costs = D(0)
    shares = {}
    locked = {}
    due = {}
    counts = dict(days=len(tape), orders=0, fills=0, actions=0, rollovers=0, sold=0, lost=0, no_fill=0, partial=0)
    grids = []
    for offset, s in enumerate(tape):
        i = start+offset
        day = days[i]
        assert day == s["day"]
        choice = arm
        if day == r.get("reverse_jump"):
            assert i >= ready and ref[i][0] == "jump" and arm in ("wait", "both")
            choice = "wait" if arm == "both" else "both"
        transition = check_signal(s, i, choice, ready, active, ref, m)
        ready = transition[0]
        active = transition[1]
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
        outside = set(shares)-set(s["targets"])
        if outside and s["targets"]:
            counts["rollovers"] += 1
        buy_at = 60 if outside else 41
        latest = {}
        for key, o in sorted(s["orders"].items(), key=lambda kv: (kv[1]["start"], kv[1]["code"])):
            c = o["code"]
            j = index[c]
            sell = o["side"] == -1
            assert c in (outside if sell else s["targets"])
            if sell:
                assert o["start"] < (60 if s["targets"] else 100)
            else:
                assert not set(shares)-set(s["targets"])
                assert all(closed <= o["start"] for code, closed in latest.items() if code in outside)
            assert key == "I"+day+str(o["start"])+c and latest.get(c, 0) <= o["start"]
            if sell:
                assert o["qty"] <= sellable[c]
            else:
                assert c not in s["opening"] or s["refill"]
            amounts = examine(o, case, m.bars[i, :, j], m.reference[i, j], day, c not in latest, buy_at)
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
        assert s["clear"] == (not shares and not locked and not due and not s["targets"] and ready <= i)
        grids.append(intraday(s, marks, i))
    assert s["day"] == r["end"] and s["clear"] and counts["days"] == int(r["days"])
    near(balance, r["final"])
    near(costs, r["fees"])
    nav = np.concatenate(([principal], *grids))
    peaks = np.maximum.accumulate(nav)
    near(np.max(peaks-nav), r["worst_yuan"])
    near(np.min(nav/peaks-1)*100, r["dd"])
    assert counts["orders"] == int(r["orders"]) and counts["fills"] == int(r["fills"])
    return dict(cash=principal, scenario=case, arm=arm, end=day, final=round(float(balance), 6), **counts)


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    native = model()
    materials = market(native)
    desk = materials[0]
    ref = signals(native, desk.days, desk.days.index("20220104"), 1105)
    print("verified complete coverage and 1105 decisions", flush=True)
    with (OUT/"summary.csv").open(encoding="utf8") as f:
        rows = {(int(r["cash"]), r["scenario"], r["arm"]): r for r in csv.DictReader(f)}
    checks = []
    with ZipFile(OUT/"states.zip") as z:
        assert len(z.namelist()) == len(rows) == 48
        for amount in (30000, 50000):
            for policy in NAMES:
                tapes = {}
                for arm in ("both", "wait", "dip"):
                    tape = json.loads(z.read(f"{amount}_{policy}_{arm}.json"))
                    assert len(tape) == 1105
                    checks.append(inspect(rows[amount, policy, arm], tape, *materials, ref))
                    tapes[arm] = tape
                for b, c in zip(tapes["wait"], tapes["dip"], strict=True):
                    for field in ("orders", "positions", "opening", "cash", "due", "locks", "actions", "free"):
                        assert b[field] == c[field], (b["day"], field)
    with (OUT/"checked.csv").open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, list(checks[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(checks)
    print({k: sum(r[k] for r in checks) for k in ("days", "orders", "fills", "actions", "rollovers")})


if __name__ == "__main__":
    run()
