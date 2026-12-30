# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_close264.py. Offline only. V264.md. Never writes to V116/V125."""
from datetime import datetime
from decimal import Decimal
from fractions import Fraction
import json
import math

import pandas as pd

from afternoon257 import OUT as AFTER, audit, symbols
from archive125 import CODES, OUT as ARCHIVE, current, jobs
from check_afternoon257 import FIELDS, afternoon, difference
from check_preopen255 import RAW as PREVIOUS, digest, encode, interval, prior_data, verify_or_seal
from check_qmt253 import strategy
from close_chain import clock_grid, read, same_daily, ticks
from counter_quote_core import select
from observation_core import require
from paired_core import parse_pair
from priority_core import rankings
from rolling_core import advance
from verify_afternoon257 import HASHES
from watch_review_core import limits, order

DAY = "2026-12-29"
NEXT = "2026-12-30"
SOURCE = ARCHIVE/DAY/"close"
OUT = ARCHIVE.parent/"v264"
SEAL = "e73498ac0e8ebafd9445276d19bad78c56dfaa356abd5aa720a12ce9a622f45e"
SIDES = ("dip", "jump")


def verify_manifest(path):
    meta = (path/"archive.json").read_bytes()
    raw = (path/"requests.jsonl").read_bytes()
    require(digest(meta+raw) == SEAL == (path/"seal.txt").read_text(), "capture changed")
    info = json.loads(meta)
    start = datetime.fromisoformat(info["started"])
    step = (DAY, "close")
    require(current(start) == step == (info["day"], info["kind"]) and info["usage"] == "archive_only"
            and info["reason"] == "missed" and not (path/"record.json").exists(), "wrong stage")
    expected = jobs("close")
    seen = {}
    failures = []
    for line in raw.splitlines():
        row = json.loads(line)
        name = row["name"]
        require(name not in seen and name in expected and row["url"] == expected[name], "request mismatch")
        a = datetime.fromisoformat(row["start"])
        b = datetime.fromisoformat(row["end"])
        require(start <= a <= b and current(a) == current(b) == step, "request timing")
        data = (path/name).read_bytes()
        require(digest(data) == row["sha256"], "changed response " + name)
        if data:
            json.loads(data)
        else:
            failures.append(name)
        seen[name] = row
    require(seen.keys() == expected.keys() and len(seen) == 424, "incomplete manifest")
    require(failures == ["002594_five.json"], "unexpected empty sample")
    return dict(seal=SEAL, requests=len(seen), empty=failures, start=min(r["start"] for r in seen.values()),
                end=max(r["end"] for r in seen.values()), archive_passed=False, orders_allowed=False)


def day_values(core, row, other):
    require([r[0] for r in core] == clock_grid() and len(row) == 6, "minute grid or action")
    require(all(len(r) == 4 and Decimal(r[1]).is_finite() and Decimal(r[1]) > 0 and r[2].isascii()
                and r[2].isdigit() and Decimal(r[3]).is_finite() and Decimal(r[3]) >= 0 for r in core),
            "invalid minute value")
    require(all(int(a[2]) <= int(b[2]) and Decimal(a[3]) <= Decimal(b[3])
                for a, b in zip(core, core[1:])), "counter reversal")
    for i, key in enumerate(("open", "close", "high", "low"), 1):
        require(Decimal(row[i]) == Decimal(other[key]) > 0, "daily prices")
    last = core[-1]
    volume = int(last[2])*100
    amount = Decimal(last[3])
    gap = max(abs(Decimal(row[5])*100-volume), abs(Decimal(other["volume"])-volume))
    require(volume > 0 and gap <= 100 and Decimal(last[1]) == Decimal(row[2]), "volume or close")
    require(Decimal(row[4]) <= amount/volume <= Decimal(row[3]), "amount")
    return float(row[2]), float(amount), float(gap)


def roll_close(prior):
    return checked_history(prior, DAY, SOURCE, PREVIOUS, "2026-12-28", {"002594"})


def checked_history(prior, day, source, previous, asof, missing_five):
    require(prior["codes"] == CODES and prior["dates"][-1] == asof, "prior alignment")
    dates = prior["dates"] + [day]
    fields = {k: [] for k in ("reference", "close", "turnover", "upper")}
    coverage = []
    for j, c in enumerate(CODES):
        daily = read(source, c, "daily")[-21:]
        cross = read(source, c, "cross")[-21:]
        require([v[0] for v in daily] == [v["day"] for v in cross] == dates, "bad calendar " + c)
        require(all(same_daily(a, b) for a, b in zip(daily[:-1], read(previous, c, "daily")[-20:], strict=True))
                and cross[:-1] == read(previous, c, "cross")[-20:], "history revised " + c)
        require([float(v[2]) for v in daily[:-1]] == [v[j] for v in prior["close"]], "prior prices " + c)
        tape = ticks(source, c, day)
        ref = Decimal(tape["prec"])
        require(ref == Decimal(daily[-2][2]) > 0, "reference " + c)
        core = [v.split() for v in tape["data"] if v[:4] <= "1500" and v[:4] != "1300"]
        values = day_values(core, daily[-1], cross[-1])
        fields["reference"].append(float(ref))
        fields["close"].append(values[0])
        for k in ("turnover", "upper"):
            fields[k].append(values[1])
        paired = c not in missing_five
        if paired:
            parse_pair(c, day, json.loads((source/(c+"_minute.json")).read_bytes()),
                       json.loads((source/(c+"_five.json")).read_bytes()))
        coverage.append(dict(code=c, grid=len(core), daily_overlap=len(daily)-1,
                             volume_gap=values[2], daily_checked=True, five_pair_checked=paired))
    rolled = advance(prior, day, dates, dict(codes=CODES, day=day, **fields))
    for k in fields:
        rolled[k] = rolled[k].tolist()
    return rolled, pd.DataFrame(coverage)


def afternoon_check(q):
    source = audit()
    require(digest((AFTER/"37/requests.json").read_bytes()) == HASHES[37], "wrong 13:37 snapshot")
    rows = []
    for c in symbols():
        earlier = select(json.loads((AFTER/"37"/(c+".json")).read_bytes()), c, DAY)
        later = ticks(SOURCE, c, DAY)
        for label in (34, 35, 36):
            a = afternoon(earlier, label, c, q)
            b = afternoon(later, label, c, q)
            flags = difference(a, b)
            rows.append(dict(code=c, label=1300+label, fields=" ".join(k for k in FIELDS if flags.get(k)),
                             changed=int(any(flags.values())), price_before=a["close"], price_after=b["close"],
                             volume_before=a["volume"], volume_after=b["volume"],
                             amount_before=a["amount"], amount_after=b["amount"]))
    require(len(rows) == 60 and audit() == source, "afternoon archive changed")
    return pd.DataFrame(rows)


def threshold(cut, ref):
    result = dict(dip_ratio=str(cut[0]/ref), jump_ratio=str(cut[1]/ref))
    result["dip_max"] = (math.ceil(1000*cut[0])-1)/1000
    result["jump_min"] = (math.floor(1000*cut[1])+1)/1000
    return result


def plan_next(q, prior, old):
    return conditional_plan(q, prior, old, DAY, NEXT, "2026-12-02")


def conditional_plan(q, prior, old, day, following, first_date):
    require(prior["dates"][-1] == day and prior["dates"][0] == first_date and
            q.STOCKS == sorted(CODES[1:]) and old["day"] == day, "day or universe mismatch")
    prices = dict(zip(CODES, prior["close"][-1], strict=True))
    ref = prices[q.ETF]
    cut = limits(prior)
    dates = [d.replace("-", "") for d in prior["dates"]]
    historical = order(prior)
    plans = {}
    for k in ("turnover", "upper"):
        history = {c: [(prior["close"][i][j], prior["reference"][i][j], prior[k][i][j]) for i in range(20)]
                   for j, c in enumerate(CODES)}
        native = q.watch_plan(following.replace("-", ""), dates, history, ref, None)
        other = rankings(dict(prior, upper=prior[k]))
        for side in SIDES:
            require(native[side] == other[side] == [c for c in historical[side] if native["amounts"][c] >= 1e8],
                    "independent ranking mismatch")
        require(abs(native["below"] - float(cut[0])) < 1e-12 and abs(native["above"] - float(cut[1])) < 1e-12,
                "ETF boundary mismatch")
        plans[k] = native
    low = plans["turnover"]
    high = plans["upper"]
    require(all(low[s] == high[s] for s in SIDES), "turnover uncertainty")
    ordered = {s: sorted(low[s], key=lambda c: not 3 < prices[c] < 90) for s in SIDES}
    rows = []
    for c in q.STOCKS:
        span = interval(prices[c])
        row = dict(code=c, original_name=q.ORIGINAL_NAMES[c], previous_close=prices[c],
                   min_if_unchanged=span[0]/100 if span else "", max_if_unchanged=span[1]/100 if span else "",
                   median_low=round(low["amounts"][c], 2), median_high=round(high["amounts"][c], 2))
        for s in SIDES:
            for key, line in [(s, low[s]), (s+"_previous", ordered[s]), (s+"_old", old[s])]:
                row[key] = line.index(c)+1 if c in line else ""
        rows.append(row)
    plan = dict(day=following, asof=day, hold_state="unknown", status="conditional_only", previous_close=ref,
                **threshold(cut, Fraction(str(ref))), **{s: low[s] for s in SIDES},
                **{s+"_previous": ordered[s] for s in SIDES}, prior_digest=digest(encode(prior)))
    return plan, pd.DataFrame(rows)


def run():
    require(__debug__, "source verification required")
    meta = verify_manifest(SOURCE)
    old = verify_or_seal()[0]
    previous = prior_data()["prior"]
    require(old["prior_digest"] == digest(encode(previous)), "V255 changed")
    result = roll_close(previous)
    coverage = result[1]
    q = strategy()
    compare = afternoon_check(q)
    prepared = plan_next(q, result[0], old)
    plan = dict(meta, **prepared[0])
    require(verify_manifest(SOURCE) == meta and len(coverage) == 106 and coverage.five_pair_checked.sum() == 105,
            "archive changed or incomplete")
    OUT.mkdir(exist_ok=True, parents=True)
    coverage.to_csv(OUT/"coverage.csv", index=False)
    compare.to_csv(OUT/"afternoon.csv", index=False)
    prepared[1].to_csv(OUT/"queue.csv", index=False)
    (OUT/"plan.json").write_bytes(encode(plan))
    print(meta)
    print("coverage", len(coverage), "max gap", coverage.volume_gap.max(), "five-minute", coverage.five_pair_checked.sum())
    print("13:37 vs close", compare.groupby("label").changed.sum().to_dict())
    print("close", plan["previous_close"], plan["dip_ratio"], plan["jump_ratio"], plan["dip_max"], plan["jump_min"])
    for s in SIDES:
        print(s, len(plan[s]), plan[s][:10], "yesterday close priority", plan[s+"_previous"][:5])
        print("added", sorted(set(plan[s][:10])-set(old[s][:10])), "left", sorted(set(old[s][:10])-set(plan[s][:10])))
    print("impossible if unchanged", prepared[1].min_if_unchanged.eq("").sum())


if __name__ == "__main__":
    run()
