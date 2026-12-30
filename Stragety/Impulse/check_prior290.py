# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_prior290.py。见V290.md。仅使用已封存的历史资料。
# 逐标的复验分钟覆盖，逐起点验证首个共同信号以及是否会排除连续基准计时。
import csv
import json
from pathlib import Path
from zipfile import ZipFile

import pandas as pd

import main_data as data
from paper_clock289 import ETF, INITIAL, inspect
from prior_clock290 import progress, starting_states
from selection_core import calendar, market_cache

OUT = data.ROOT/"v290"
BASE = Path(__file__).resolve().parent
ARCHIVE = data.ROOT/"v289"/"historical_only.zip"


def read_table(name):
    with (BASE/name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load():
    codes = sorted(r["code"] for r in read_table("original105.csv"))
    cache = market_cache(codes, OUT)
    fund = cache[0][ETF]
    days = cache[1]
    assert len(cache[0]) == 106 and len(days) == 1437
    assert str(days[0].date()) == "2020-09-01" and str(days[-1].date()) == "2026-08-06"
    print("Verified", len(cache[0]), days[0], days[-1], flush=True)
    index = data.times(calendar())[-241*len(days):]
    tape = pd.read_parquet(data.ROOT/"v64/data/510300.pq", filters=[
        ("timestamp", ">=", days[0]), ("timestamp", "<", days[-1]+pd.Timedelta(days=1))])
    daily = data.check(tape.set_index("timestamp"), ETF, index)
    assert all(t.hour == 10 and t.minute == 0 for t in index[30::241])
    assert (daily[:, -1, 3] == fund["close"]).all()
    assert (daily[:, 30, 3] == fund["bars"][:, 30, 3]).all()
    dates = days.strftime("%Y%m%d").tolist()
    high = daily[:, :, 1].max(axis=1).tolist()
    low = daily[:, :, 2].min(axis=1).tolist()
    ten = daily[:, 30, 3].tolist()
    assert all(a <= p <= b for a, p, b in zip(low, ten, high, strict=True))
    first = dates.index("20220104")
    with ZipFile(ARCHIVE) as z:
        names = sorted(z.namelist())
        assert names == [d+".json" for d in dates[first:dates.index("20260728")+1]]
        inputs = []
        def records():
            for i, name in enumerate(names, first):
                raw = z.read(name)
                s = json.loads(raw)
                assert s["dates"] == dates[i-20:i]
                assert s["snapshot"][ETF]["close"] == ten[i]
                assert s["snapshot"][ETF]["ref"] == fund["reference"][i]
                hist = s["prior"][ETF]
                assert [v[0] for v in hist] == fund["close"][i-20:i].tolist()
                assert [v[1] for v in hist] == fund["reference"][i-20:i].tolist()
                highs = [(dates[j], low[j], high[j]) for j in range(i-11, i)]
                tens = [(dates[j], ten[j], ten[j]) for j in range(i-11, i)]
                inputs.append((s["dates"], hist, highs, tens))
                yield name, raw
        rows = list(inspect(records()))
    return rows, inputs


def independent(dates, history, prices):
    # Forward transition of all states. Allow no trigger every day, regardless of ETF.
    states = set(range(12))
    for p in prices:
        i = dates.index(p[0])
        top = p[2]/history[i][1]
        bottom = p[1]/history[i][1]
        short = top
        for j in range(i-1, i-10, -1):
            ratio = history[j][0]/history[j][1]
            top *= ratio
            bottom *= ratio
            if j >= i-2:
                short *= ratio
        next_states = {max(0, t-1) for t in states}
        if 0 in states:
            if bottom <= .96+1e-12:
                next_states.add(11)
            if top >= .96-1e-12 and short >= 1.025-1e-12:
                next_states.add(2)
        states = next_states
    return states


def verify_one(rows, first, prior, previous, starts):
    dates = prior[0]
    history = prior[1]
    daily = starting_states(dates, history, "daily", prior[2])
    precise = starting_states(dates, history, "ten", prior[3])
    assert daily == independent(dates, history, prior[2])
    assert precise == independent(dates, history, prior[3])
    original = rows[first-1]["left"] if first else 0
    assert {0, original} <= precise <= daily <= INITIAL
    assert rows[first]["day"] == previous["start"]
    # V289 'fresh' and 'certain' use the original archive start. Recompute for the new start.
    cold = 0
    queue = []
    eligible = list(range(first, first+12))
    for i in range(first, len(rows)):
        r = rows[i]
        yes = r["potential"] != "cash"
        fresh = cold == 0 and yes
        certain = all(x <= i for x in eligible) and yes
        assert fresh == (yes and eligible[0] <= i)
        queue.append(dict(r, fresh=fresh, certain=certain))
        cold = cold-1 if cold else {"dip": 11, "jump": 2, "cash": 0}[r["potential"]]
        if yes:
            following = i+(12 if r["potential"] == "dip" else 3)
            eligible = [following if t <= i else t for t in eligible]
    paper = next((r["day"] for r in queue if r["fresh"]), "")
    assert paper == previous["first_paper"]
    result = dict(start=previous["start"], paper=paper, original=previous["first_original"], prior_left=original)
    last = set()
    for name, states in (("none", INITIAL), ("daily", daily), ("ten", precise)):
        ready = [first+t for t in sorted(states)]
        hits = set()
        for i, entry in enumerate(progress(queue, states), first):
            trigger = entry["potential"]
            hit = entry["common_if_verified"]
            yes = trigger != "cash"
            assert entry["before"] == sorted({max(0, x-i) for x in ready})
            assert hit == (yes and all(x <= i for x in ready))
            if hit:
                assert rows[i]["fresh"]
                hits.add(i)
            if yes:
                following = i+(12 if trigger == "dip" else 3)
                ready = [following if when <= i else when for when in ready]
        assert last <= hits
        last = hits
        at = min(hits) if hits else None
        if name == "none":
            assert len(hits) == int(previous["common_count"])
            assert previous["first_common"] == (rows[at]["day"] if hits else "")
        result[name+"_states"] = " ".join(map(str, sorted(states)))
        result[name+"_first"] = rows[at]["day"] if hits else ""
        result[name+"_wait"] = at-first if hits else ""
        result[name+"_hits"] = len(hits)
        if hits:
            starts[at][name] += 1
    return result


def write(name, rows):
    with (OUT/(name+".csv")).open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run():
    if not __debug__:
        raise RuntimeError("requires assertions")
    OUT.mkdir(parents=True, exist_ok=True)
    payload = load()
    rows = payload[0]
    previous = read_table("V289_starts.csv")
    assert len(rows) == len(previous) == len(payload[1]) == 1105
    starts = {i: dict(day=r["day"], direction=r["potential"], opening=" ".join(r["opening"]),
                      none=0, daily=0, ten=0) for i, r in enumerate(rows) if r["fresh"]}
    results = [verify_one(rows, i, p, previous[i], starts) for i, p in enumerate(payload[1])]
    write("starts", results)
    write("rounds", list(starts.values()))
    for name in ("none", "daily", "ten"):
        print(name, sum(bool(r["paper"]) and r["paper"] == r[name+"_first"] for r in results),
              sum(bool(r[name+"_first"]) for r in results), sum(r[name+"_hits"] for r in results))


if __name__ == "__main__":
    run()
