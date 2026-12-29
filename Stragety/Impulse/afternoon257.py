# -*- coding: utf-8 -*-
"""python Stragety/Impulse/afternoon257.py [capture]. One-time public timing study. See V257.md."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import sys
import time
import urllib.request

from observation_core import require
from quotes94 import HERE, sources

ROOT = HERE.parents[1]/"output/impulse"
OUT = ROOT/"v257"
LADDER = ROOT/"v255"/"plan.json"
FROZEN = "e9de9046827c30963589f22e81cfd7b805392f60edeefbe4a83f0a830f1b0018"
ZONE = timezone(timedelta(hours=8))
DAY = "2026-12-29"
STEPS = (35, 36, 37)


def now():
    return datetime.now(ZONE)


def at(minute):
    require(minute in STEPS, "unplanned sample")
    return datetime.fromisoformat(f"{DAY}T13:{minute:02}:03+08:00")


def symbols():
    raw = LADDER.read_bytes()
    require(sha256(raw).hexdigest() == FROZEN, "pre-open order changed")
    plan = json.loads(raw)
    names = list(dict.fromkeys(["510300"]+plan["dip"][:10]+plan["jump"][:10]))
    require(plan["day"] == DAY and len(names) == 20, "scope changed")
    return names


def get_one(minute, c):
    url = sources(c)["minute"]
    folder = OUT/str(minute)
    start = now()
    row = dict(code=c, url=url, start=start.isoformat())
    try:
        require(at(minute) <= start < at(minute)+timedelta(seconds=27), "outside start window")
        with urllib.request.urlopen(url, timeout=8) as response:
            raw = response.read()
        end = now()
        row.update(end=end.isoformat(), sha256=sha256(raw).hexdigest())
        with (folder/(c+".json")).open("xb") as f:
            f.write(raw)
    except Exception as exc:
        row.update(error=str(exc), failed_at=now().isoformat())
    return row


def capture():
    names = symbols()
    require(at(35)-timedelta(minutes=10) <= now() < at(35), "start before 13:35:03 within ten minutes")
    OUT.mkdir(parents=True, exist_ok=False)
    meta = dict(start=now().isoformat(), name="afternoon_only", source=FROZEN, codes=names,
                samples=list(STEPS), program=sha256(HERE.joinpath("afternoon257.py").read_bytes().replace(b"\r\n", b"\n")).hexdigest())
    with (OUT/"plan.json").open("x", encoding="utf8") as f:
        json.dump(meta, f, sort_keys=True)
    for minute in STEPS:
        folder = OUT/str(minute)
        folder.mkdir(exist_ok=False)
        print("waiting", at(minute).isoformat(), flush=True)
        remaining = (at(minute)-now()).total_seconds()
        while remaining > 0:
            time.sleep(min(5., remaining))
            remaining = (at(minute)-now()).total_seconds()
        with ThreadPoolExecutor(3) as pool:
            rows = list(pool.map(lambda c: get_one(minute, c), names))
        raw = json.dumps(rows, sort_keys=True).encode()
        with (folder/"requests.json").open("xb") as f:
            f.write(raw)
        with (folder/"seal.txt").open("x", encoding="ascii") as f:
            f.write(sha256(raw).hexdigest())
        print(minute, now().isoformat(), len(rows), "errors", sum("error" in row for row in rows), flush=True)


def timings(minute, rows):
    require([r["code"] for r in rows] == symbols(), "wrong selection or ordering")
    for row in rows:
        c = row["code"]
        require("error" not in row and row["url"] == sources(c)["minute"], "failed request " + c)
        start = datetime.fromisoformat(row["start"])
        end = datetime.fromisoformat(row["end"])
        require(start.tzinfo == end.tzinfo == ZONE and at(minute) <= start <= end < at(minute)+timedelta(seconds=27),
                "late response " + c)


def audit():
    names = symbols()
    meta = json.loads((OUT/"plan.json").read_bytes())
    require(meta["codes"] == names and meta["source"] == FROZEN and meta["samples"] == list(STEPS)
            and meta["name"] == "afternoon_only" and datetime.fromisoformat(meta["start"]) < at(35),
            "wrong plan or time")
    program = HERE.joinpath("afternoon257.py").read_bytes().replace(b"\r\n", b"\n")
    require(meta["program"] == sha256(program).hexdigest(), "changed collector")
    results = {}
    for minute in STEPS:
        folder = OUT/str(minute)
        raw = (folder/"requests.json").read_bytes()
        require(sha256(raw).hexdigest() == (folder/"seal.txt").read_text(), "changed requests")
        rows = json.loads(raw)
        timings(minute, rows)
        for row in rows:
            raw = (folder/(row["code"]+".json")).read_bytes()
            require(sha256(raw).hexdigest() == row["sha256"], "response changed")
        results[minute] = rows
    return results


if __name__ == "__main__":
    require(sys.argv[1:] in ([], ["capture"]), "usage: afternoon257.py [capture]")
    if len(sys.argv) == 2:
        capture()
    for step, requests in audit().items():
        print(step, min(r["start"] for r in requests), max(r["end"] for r in requests))
