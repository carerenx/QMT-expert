# -*- coding: utf-8 -*-
"""python Stragety/Impulse/snapshot255.py [fetch]. V255.md, pre-open research only."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import sys
import urllib.request

from observation_core import require
from quotes94 import HERE, CODES, sources

OUT = HERE.parents[1] / "output/impulse/v255"
RAW = OUT / "raw"
START = "2026-12-29T08:57:00+08:00"
END = "2026-12-29T09:15:00+08:00"
PREV = "2026-12-28"
JOBS = {f"{c}_{k}.json": sources(c)[k] for c in CODES for k in ("daily", "cross", "minute")}


def now():
    return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="microseconds")


def inside(stamp):
    value = datetime.fromisoformat(stamp)
    return value.utcoffset() == timedelta(hours=8) and datetime.fromisoformat(START) <= value < datetime.fromisoformat(END)


def validate(name, body):
    code = name[:6]
    content = json.loads(body)
    if name.endswith("_cross.json"):
        require(any(r["day"] == PREV for r in content), "no Sina daily for " + PREV)
        return
    sym = ("sh" if code[0] in "56" else "sz") + code
    require(content["code"] == 0, "Tencent error")
    data = content["data"][sym]
    if name.endswith("_daily.json"):
        require(any(r[0] == PREV for r in data["day"]), "no Tencent daily for " + PREV)
    else:
        require(any(r["date"] == PREV.replace("-", "") for r in data["data"]), "no minute for " + PREV)


def fetch(name):
    path = RAW / name
    if path.is_file():
        return
    start = now()
    require(inside(start), "outside independent pre-open study")
    meta = dict(name=name, url=JOBS[name], start=start)
    try:
        with urllib.request.urlopen(JOBS[name], timeout=10) as response:
            raw = response.read()
        end = now()
        require(inside(end), "outside acquisition period")
        meta.update(end=end, sha256=sha256(raw).hexdigest())
        validate(name, raw)
    except Exception as exc:
        meta.update(failed=now(), error=str(exc))
        with (RAW / (name+"."+start[11:26].replace(":", "")+".fail")).open("x", encoding="utf8") as f:
            json.dump(meta, f, ensure_ascii=False)
        return
    with path.open("xb") as f:
        f.write(raw)
    with path.with_suffix(".meta").open("x", encoding="utf8") as f:
        json.dump(meta, f, sort_keys=True)


def manifest():
    records = []
    for name, url in JOBS.items():
        path = RAW / name
        meta = json.loads(path.with_suffix(".meta").read_bytes())
        require(meta["name"] == name and meta["url"] == url and inside(meta["start"]) and inside(meta["end"])
                and meta["start"] <= meta["end"], "invalid request metadata")
        raw = path.read_bytes()
        require(meta["sha256"] == sha256(raw).hexdigest(), "response changed")
        validate(name, raw)
        records.append(meta)
    return json.dumps(records, sort_keys=True).encode()


def run(download):
    ledger = OUT/"manifest.json"
    if download:
        require(inside(now()) and not ledger.exists(), "outside pre-open period or already sealed")
        RAW.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(3) as pool:
            first = list(JOBS)[:3]
            list(pool.map(fetch, first))
            require(all((RAW / n).is_file() for n in first), "ETF precheck incomplete")
            list(pool.map(fetch, list(JOBS)[3:]))
        pending = [n for n in JOBS if not (RAW/n).is_file()]
        require(not pending, f"{len(pending)} missing, first {pending[:6]}")
        with ledger.open("xb") as f:
            f.write(manifest())
    data = manifest()
    require(ledger.read_bytes() == data, "archive changed")
    print(len(JOBS), sha256(data).hexdigest(), max(r["end"] for r in json.loads(data)))


if __name__ == "__main__":
    require(sys.argv[1:] in ([], ["fetch"]), "usage: snapshot255.py [fetch]")
    run(len(sys.argv) == 2)
