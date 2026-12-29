# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_public270.py. Offline archive check only. See V270.md."""
from hashlib import sha256
import json
import pandas as pd

from afternoon257 import audit, OUT as AFTERNOON
from check_qmt253 import strategy
from main_data import ROOT
from observation_core import require
from public_book_core import read_one
from quotes94 import CODES
from verify_afternoon257 import HASHES


OUT = ROOT/"v270"
FULL = [
    (98, "2026-12-21", 1001, "4bed395b18125c14383a57c150f515a5fb439ff289629a2dd177d361db5761f7"),
    (107, "2026-12-22", 1002, "a49a1fb055ab65ae2181f27d1ec60c5c6cce477a63be5d7392c275f2a0beb7ed"),
    (116, "2026-12-28", 1002, "77baae75eccc32301f200328b3fa5abdb3f3073fd32fbeaae7e081503cc28e65"),
]
PROBES = {
    38: "9ae823241c8f2a39d3c65ab43cded0b97cd353a4c1939ba901397226aa45525e",
    39: "e0948256d01294edcba5f1095835d1c43b57a8222a0fd2f9edec7692a9f3f13e",
}


def manifest(folder, fingerprint):
    stream = (folder/"requests.jsonl").read_bytes()
    require(sha256(stream).hexdigest() == fingerprint, "manifest changed")
    return [json.loads(x) for x in stream.splitlines()]


def history(q):
    entries = []
    for version, day, clock, fingerprint in FULL:
        directory = ROOT/("v"+str(version))/day
        if version == 116:
            directory = directory/"morning"
        batch = manifest(directory, fingerprint)
        rows = [r for r in batch if r["name"].endswith("_minute.json")]
        require(len(rows) == len(CODES) and {r["name"] for r in rows} == {c+"_minute.json" for c in CODES},
                "wrong pool")
        for row in rows:
            code = row["name"][:6]
            if code != "510300":
                entries.append(read_one(q, directory, row, code, day, clock, 1000, "_minute.json"))
    day = "2026-12-28"
    for minute, fingerprint in PROBES.items():
        directory = ROOT/"v203"/day/str(minute)
        data = (directory/"record.json").read_bytes()
        require(sha256(data).hexdigest() == fingerprint, "wrong V203 archive")
        record = json.loads(data)
        rows = manifest(directory, record["manifest"])
        require([r["code"] for r in rows] == record["context"]["scope"]["codes"] and len(rows) == 10,
                "probe codes changed")
        for row in rows:
            if row["code"] != "510300":
                entries.append(read_one(q, directory, row, row["code"], day, (1008 if minute == 38 else 1009),
                                        (1007 if minute == 38 else 1008), "_minute.json"))
    afternoon = audit()
    for step, fingerprint in HASHES.items():
        directory = AFTERNOON/str(step)
        require(sha256((directory/"requests.json").read_bytes()).hexdigest() == fingerprint,
                "wrong V257 archive")
        for row in afternoon[step]:
            if row["code"] != "510300":
                entries.append(read_one(q, directory, row, row["code"], "2026-12-29",
                                        1300+step, 1299+step, ".json"))
    require(len(entries) == 390 and len({(r["day"], r["clock"], r["code"]) for r in entries}) == 390,
            "archive scope mismatch")
    return entries


def report(rows):
    good = [r for r in rows if r["status"] == "ok"]
    clocks = [r["lag"] for r in rows if "lag" in r]
    result = dict(n=len(rows), same=len(good), prior=sum(r["status"] == "prior" for r in rows),
                  future=sum(r["status"] == "future" for r in rows), invalid=sum(r["status"] == "invalid" for r in rows),
                  min_s=round(min(clocks), 3) if clocks else None, max_s=round(max(clocks), 3) if clocks else None,
                  positive_lots=sum(r["lots"] > 0 for r in good))
    for side in ["buy", "sell"]:
        result[side+"_minimum"] = min((r[side+"_margin"] for r in good), default=None)
        result[side+"_outside"] = sum(r[side+"_margin"] < 0 for r in good)
        result[side+"_top"] = sum(r[side+"_top"] > 0 for r in good)
        result[side+"_reaches"] = sum(r[side+"_reaches"] for r in good)
        result[side+"_thin"] = sum(r[side+"_thin"] for r in good)
        result[side+"_short"] = sum(r[side+"_short"] for r in good)
        result[side+"_enough"] = sum(r[side+"_enough"] for r in good)
    return result


def run():
    q = strategy()
    require(q.MODE == "OBSERVE" and not q.ACCOUNT and not q.LIVE_CAPITAL, "observer required")
    rows = history(q)
    groups = sorted(set((r["day"], r["clock"]) for r in rows))
    tables = []
    for day, clock in groups:
        part = [r for r in rows if r["day"] == day and r["clock"] == clock]
        for venue in ("all", "SH", "SZ"):
            sample = [r for r in part if venue == "all" or r["venue"] == venue]
            tables.append(dict(day=day, clock=clock, venue=venue, **report(sample)))
    OUT.mkdir(exist_ok=True, parents=True)
    frame = pd.DataFrame(tables).convert_dtypes()
    frame.to_csv(OUT/"batches.csv", index=False)
    pd.DataFrame(rows).convert_dtypes().to_csv(OUT/"details.csv", index=False)
    print(frame[frame.venue == "all"].to_string(index=False))
    print("prior minute study", report([r for r in rows if r["label"] != 1000]))
    print("broad mornings", report([r for r in rows if r["label"] == 1000]))
    print("invalid", sorted(set(r["reason"] for r in rows if r["reason"])))


if __name__ == "__main__":
    run()
