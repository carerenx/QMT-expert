# -*- coding: utf-8 -*-
# python Stragety/Impulse/continuous315.py。见V315.md。本地分钟逐日复算，不提供实盘入口。
# 原105双方向、急涨只占三日不买、仅急跌。连续账户到期再判断，持股与应收跨轮保留。
# 急跌优先12日半预算第4日确认，急涨3日。先卖后买。两档本金各8套原定撮合条件。
import csv
from datetime import datetime
from hashlib import sha256
import json
import math
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

from main_data import ROOT
from paired_pool307 import confirm, quote, rank
from paper_review296 import allocation, ceiling, quotes
from refill_risk308 import intraday, stamp
from single_exit306 import mark
from stress_round314 import PLAN, cap, process
from trial_cash310 import market, risk


OUT = ROOT/"v315"
ORIGINAL = ROOT/"v302"/"20220104_original.zip"
ARMS = ("both", "wait", "dip")
CAPITALS = (30000, 50000)
START = "20220104"
END = "20260728"


def inputs():
    with (Path(__file__).parent/"original105.csv").open(encoding="utf-8-sig") as f:
        codes = sorted(r["code"] for r in csv.DictReader(f))
    assert len(set(codes)) == 105 and sha256(" ".join(codes).encode()).hexdigest() == (
        "4c05075ac19f727ee34efebcf188b0dd0a3b1492aa2686728d2d0d8e479faa70")
    return market(SimpleNamespace(STOCKS=codes))


def save(name, items):
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT/(name+".csv")).open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, list(items[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(items)


def prepare(desk):
    # From completed historical bars and today's 10:00 only. Do not consult archived targets.
    m = desk.m
    signals = {}
    for i in range(desk.days.index(START), desk.days.index(END)+1):
        ratios = m.close[i-9:i, 0]/m.reference[i-9:i, 0]
        bar = m.bars[i, 30, 0]
        assert bar[3] > 0 and bar[4] > 0
        ten = bar[3]/m.reference[i, 0]
        down = math.prod(ratios)*ten-1 < -.04
        up = math.prod(ratios[-2:])*ten-1 > .025
        if down or up:
            ranked = rank(m, i)
            assert ranked[0] == ("dip" if down else "jump")
            signals[i] = (ranked[0], ranked[1][:5])
        else:
            signals[i] = ("cash", [])
    assert len(signals) == 1105
    return signals


def schedule(before, signal, arm):
    if before.get("left", 0):
        return dict(mode=before["mode"], targets=before["targets"], left=before["left"]-1,
                    confirmed=before["confirmed"], event="", blocked=before["blocked"])
    mode = signal[0]
    if mode == "jump" and arm != "both":
        blocked = arm == "wait"
        return dict(mode="cash", targets=[], left=2 if blocked else 0, confirmed=False,
                    event="skip" if blocked else "", blocked=blocked)
    return dict(mode=mode, targets=signal[1], left={"cash": 0, "dip": 11, "jump": 2}[mode],
                confirmed=False, event=mode if mode != "cash" else "", blocked=False)


def propose(s, a, quotes_at, minute, buy_at, buyers, policy):
    orders = a["orders"]
    pending = {o["code"] for o in orders.values() if o["closed"] is None}
    unsold = set(a["pos"])-set(s["targets"])
    if unsold and minute < (60 if s["targets"] else 100):
        names = unsold-pending
        side = -1
    elif buyers and not pending and not unsold and buy_at <= minute < buy_at+20:
        names = buyers
        side = 1
        if minute == buy_at:
            a["budget"] = allocation(s, a, quotes_at, names, policy.floors)
        if a["budget"] is None:
            return
    else:
        return
    reserved = 0.
    for c in sorted(names):
        prior = [o for o in orders.values() if o["code"] == c]
        if c in a["exhausted"] or any(o["filled"] < o["qty"] and minute-o["start"] <= 5 for o in prior):
            continue
        q = quotes_at[c]
        if not q["volume"]:
            continue
        price = ceiling(q, side)
        if side == 1:
            room = a["budget"][c]
            want = int(room/(price*100))*100
            while want > 0 and policy.debit(want*price) > room:
                want -= 100
            if not want:
                a["exhausted"].append(c)
                continue
        else:
            want = min(a["free"][c], a["pos"][c])
        qty = cap(q, want, policy)
        if not qty:
            continue
        if q["outside"]:
            raise ValueError("申请时量价不符 "+s["day"]+" "+c)
        if side == 1:
            reserved += policy.debit(qty*price)
        key = "I"+s["day"]+str(minute)+c
        assert key not in orders
        orders[key] = dict(code=c, side=side, start=minute, qty=qty, limit=price, lost=policy.lost and not prior,
                           filled=0, gross=0., fees=0., deals={}, last=minute-1, final=None, closed=None)
    assert reserved <= a["cash"]+1e-5


def execute(desk, i, s, a, policy):
    targets = set(s["targets"])
    sellers = set(s["opening"])-targets
    buyers = targets if s["refill"] else targets-set(s["opening"])
    buy_at = 60 if sellers else 41
    m = desk.m
    orders = a["orders"]
    refs = {c: float(m.reference[i, desk.index[c]]) for c in sorted(targets | sellers)}
    for minute in range(40, 112):
        pending = [o for o in orders.values() if o["closed"] is None]
        unsold = set(a["pos"])-targets
        if not pending:
            if unsold:
                if minute >= (60 if targets else 100):
                    break
            elif not buyers-set(a["exhausted"]) or minute >= buy_at+20:
                break
            elif minute < buy_at:
                continue
            elif minute > buy_at and a["budget"] is None:
                break
        label = minute-2
        data = {c: quote(m.bars[i, label, desk.index[c]], ref) for c, ref in refs.items()}
        quotes(data, refs)
        for o in pending:
            if label >= o["start"]:
                process(o, data[o["code"]], label, float(m.sell_tax[i]), a, policy)
        if minute <= 99:
            propose(s, a, data, minute, buy_at, buyers, policy)
    assert all(o["closed"] and o["final"] == o["filled"] for o in orders.values())
    s.update(orders=orders, cash=a["cash"], positions=a["pos"], free=a["free"])


def match(s, old):
    for key in ("mode", "targets", "left", "opening", "positions", "free", "due", "locks",
                "confirmed", "refill", "actions"):
        assert s[key] == old[key], (s["day"], key, s[key], old[key])
    for key in ("initial", "cash"):
        assert abs(s[key]-old[key]) < 1e-5
    assert s["trigger"] == old["clock"]["potential"] and s["orders"].keys() == old["orders"].keys()
    for key, o in s["orders"].items():
        archived = old["orders"][key]
        for field in ("code", "side", "qty", "filled", "final", "start", "closed", "limit"):
            assert o[field] == archived[field], (key, field)
        assert o["deals"].keys() == archived["deals"].keys()
        for t, fill in o["deals"].items():
            assert all(abs(x-y)<1e-7 for x,y in zip(fill, archived["deals"][t], strict=True))


def replay(desk, marks, signals, capital, arm, policy, archive=None, override=None):
    previous = dict(cash=float(capital), positions={}, due={}, locks={})
    tape = []
    for i, signal in signals.items():
        entry = desk.open(i, previous)
        s = entry[0]
        choice = arm if override is None else override.get(s["day"], arm)
        s.update(schedule(previous, signal, choice))
        s["trigger"] = signal[0]
        if s["mode"] == "dip" and s["left"] == 8:
            s["confirmed"] = confirm(desk.m, i)
        s["refill"] = (s["mode"] == "dip" and s["left"] == 8 and s["confirmed"]
                       and set(s["opening"]) <= set(s["targets"]))
        s["exposure"] = .5 if s["mode"] == "dip" and not s["confirmed"] else 1.
        execute(desk, i, s, entry[1], policy)
        if archive is not None:
            match(s, json.loads(archive.read(s["day"]+".json")))
        rec = mark(desk.m, i, desk.index, s, START, s["mode"])
        s["nav"] = rec["nav"]
        s["clear"] = not (s["positions"] or s["due"] or s["locks"] or s["targets"] or s["left"] or s["blocked"])
        tape.append(s)
        previous = s
    return tape


def metrics(desk, marks, key, tape, stop):
    part = tape[:stop+1]
    initial = key[0]
    base_i = desk.days.index(START)
    days = [s["day"] for s in part]
    grids = [intraday(s, marks, base_i+k, s) for k, s in enumerate(part)]
    years = []
    for year in sorted(set(d[:4] for d in days)):
        indexes = [j for j, d in enumerate(days) if d[:4] == year]
        start = indexes[0]
        finish = indexes[-1]
        opening = part[start-1]["nav"] if start else initial
        nav = part[finish]["nav"]
        years.append(dict(cash=initial, scenario=key[1], arm=key[2], year=year, end=days[finish],
                          opening=round(opening, 6), nav=round(nav, 6), pct=round((nav/opening-1)*100, 6),
                          dd=round(risk(opening, days[start:finish+1], grids[start:finish+1])["dd"], 6)))
    length = (datetime.strptime(days[-1], "%Y%m%d")-datetime.strptime(desk.days[base_i-1], "%Y%m%d")).days
    assert part[-1]["clear"]
    final = part[-1]["cash"]
    orders = [o for s in part for o in s["orders"].values()]
    fees = math.fsum(o["fees"] for o in orders)
    received = math.fsum(a[4] for s in part for a in s["actions"].values())
    assert abs(initial-math.fsum(o["gross"]*o["side"] for o in orders)-fees+received-final) < 1e-5
    row = dict(cash=initial, scenario=key[1], arm=key[2], start=START, days=len(days), end=days[-1],
               final=round(final, 6), cagr=round(((final/initial)**(365.25/length)-1)*100, 6),
               orders=len(orders), fills=sum(len(o["deals"]) for o in orders), fees=round(fees, 6),
               dips=sum(s["event"] == "dip" for s in part), jumps=sum(s["event"] == "jump" for s in part),
               skip=sum(s["event"] == "skip" for s in part), held=sum(bool(s["positions"]) for s in part),
               max_stocks=max(len(s["positions"]) for s in part), tail_days=len(tape)-len(part),
               end_nav=round(tape[-1]["nav"], 6), end_clear=int(tape[-1]["clear"]))
    for field, value in risk(initial, days, grids).items():
        row[field] = round(value, 7) if isinstance(value, float) else value
    values = np.round(np.concatenate(([initial], *grids)), 8)
    amounts = np.maximum.accumulate(values)-values
    low = int(amounts.argmax())
    high = int(values[:low+1].argmax())
    def at(n):
        return stamp(days[(n-1)//241], (n-1) % 241) if n else "start"
    row.update(worst_yuan=round(float(amounts[low]), 6), yuan_peak=at(high), yuan_trough=at(low))
    return row, years


def event_dates(tape, tag):
    return [s["day"] for s in tape if s["event"] == tag]


def compare(tapes, summaries, stop):
    result = []
    for capital in CAPITALS:
        for policy in PLAN:
            key = (capital, policy.name)
            a, b, c = [tapes[key+(arm,)][:stop+1] for arm in ARMS]
            assert event_dates(a, "dip") == event_dates(b, "dip")
            assert event_dates(a, "jump") == event_dates(b, "skip")
            before = set(event_dates(a, "dip"))
            after = set(event_dates(c, "dip"))
            both, wait, dip = [summaries[key+(arm,)] for arm in ARMS]
            result.append(dict(cash=capital, scenario=policy.name,
                               both_minus_wait=round(both["final"]-wait["final"], 6),
                               dip_minus_wait=round(dip["final"]-wait["final"], 6),
                               dip_minus_both=round(dip["final"]-both["final"], 6),
                               dd_change=round(abs(dip["dd"])-abs(both["dd"]), 6),
                               fee_saved=round(both["fees"]-dip["fees"], 6),
                               added=" ".join(sorted(after-before)), removed=" ".join(sorted(before-after))))
    return result


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    data = inputs()
    signals = prepare(data[0])
    print("verified 106 x 1437 x 241, decisions", len(signals), flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    tapes = {}
    with ZipFile(ORIGINAL) as archive, ZipFile(OUT/"states.zip", "w", compression=ZIP_DEFLATED) as out:
        for capital in reversed(CAPITALS):
            for policy in PLAN:
                for arm in ARMS:
                    key = (capital, policy.name, arm)
                    ref = archive if key == (50000, "base", "both") else None
                    tape = replay(*data, signals, capital, arm, policy, ref)
                    tapes[key] = tape
                    out.writestr(f"{capital}_{policy.name}_{arm}.json", json.dumps(tape, allow_nan=False, sort_keys=True))
                print(capital, policy.name, "replayed", flush=True)
    stop = max(i for i in range(len(signals)) if all(tape[i]["clear"] for tape in tapes.values()))
    summaries = {}
    years = []
    for key, tape in tapes.items():
        detail = metrics(*data, key, tape, stop)
        summaries[key] = detail[0]
        years.extend(detail[1])
    contrasts = compare(tapes, summaries, stop)
    save("summary", list(summaries.values()))
    save("years", years)
    save("contrasts", contrasts)
    events = []
    for i, signal in enumerate(signals.values()):
        if signal[0] == "cash":
            continue
        row = dict(day=tape[i]["day"], trigger=signal[0], names=" ".join(signal[1]))
        for arm in ARMS:
            s = tapes[50000, "base", arm][i]
            row[arm] = s["event"] or ("blocked" if s["blocked"] else "carry")
            if arm == "dip" and signal[0] == "jump" and s["mode"] == "cash":
                row[arm] = "ignore"
            row[arm+"_left"] = s["left"]
        events.append(row)
    save("events", events)
    print("paired", len(contrasts), "last common clearance", tape[stop]["day"])


if __name__ == "__main__":
    run()
