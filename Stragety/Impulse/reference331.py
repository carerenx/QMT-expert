# -*- coding: utf-8 -*-
# python Stragety/Impulse/reference331.py  只读V318包和本地BaoStock日线，核实成交与参考价。
# 仅分析原105股，510300不变。另将600570送股保守税额从应收扣除一次。离线研究见V331.md。
from copy import copy
import csv
from hashlib import sha256
import json
from math import isfinite

from inputs318 import load, PACK, require
from main_data import ROOT


OUT = ROOT / "v331"
SOURCE = ROOT / "dot_full_daily_actual_market_20270102"
DIGEST = "8a2403458d89008dd3123e83352aee18934d741385e929093041ef9f553b5194"
BONUS = "20220818"
STOCK = "600570"


def save(name, rows, folder=OUT):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder/(name+".csv")).open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def check_day(day, blob, digest, codes):
    require(sha256(blob).hexdigest() == digest, day+" source changed")
    lines = blob.splitlines()
    header = lines[0].decode("utf-8-sig").split(",")
    require(header[:12] == "date code open high low close preclose volume amount adjustflag turn tradestatus".split(),
            "unexpected BaoStock fields")
    require(len(day) == 10 and day >= "2020-01-01", "date")
    found = {}
    for line in lines[1:]:
        key = line[11:20]
        if key not in codes:
            continue
        fields = line.decode("utf8").split(",")
        code = codes[key]
        require(fields[0] == day and fields[1].encode() == key and fields[9] == "3", day+" source row")
        require(code not in found and fields[11] in ("1", "0"), day+" duplicate or status")
        close = float(fields[5])
        ref = float(fields[6])
        traded = fields[11] == "1"
        require(isfinite(close) and close > 0 and (not traded or isfinite(ref) and ref > 0), day+" prices")
        found[code] = (traded, close, ref)
    require(len(found) == len(codes), day+" missing")
    return found


def compare(m, marks):
    blob = (SOURCE/"source_manifest.json").read_bytes()
    require(sha256(blob).hexdigest() == DIGEST, "source manifest")
    manifest = json.loads(blob)
    daily = {r["date"]: r for r in manifest}
    require(len(daily) == len(manifest), "duplicate session")
    codes = {(("sh." if c.startswith("6") else "sz.")+c).encode(): c for c in m.codes[1:]}
    updated = copy(m)
    updated.reference = m.reference.copy()
    changes = []
    checks = []
    for i, day in enumerate(m.days.strftime("%Y-%m-%d")):
        entry = daily[day]
        raw = (ROOT / entry["path"]).read_bytes()
        found = check_day(day, raw, entry["sha256"], codes)
        matched = 0
        before = len(changes)
        for j, c in enumerate(m.codes[1:], 1):
            values = found[c]
            traded = bool(marks[c]["traded"][i].any())
            require(values[0] == traded and abs(values[1]-m.close[i, j]) < .005, day+" "+c)
            if not traded:
                continue
            matched += 1
            if not i:
                continue
            ref = values[2]
            native = float(m.reference[i, j])
            updated.reference[i, j] = ref
            if abs(ref-native) > 1e-7:
                changes.append(dict(day=day, code=c, original=round(native, 9), actual=ref,
                                    gap=round(ref-native, 9), bp=round((ref/native-1)*10000, 6),
                                    net_div=round(float(m.div[i, j]), 9), factor=float(m.split[i, j])))
        checks.append(dict(day=day, matched=matched, suspended=len(codes)-matched,
                           differences=len(changes)-before, sha256=entry["sha256"]))
    # Only m.reference is read in the signal and matching routines. Keep derived factors consistent.
    import pandas as pd
    updated.adjusted = pd.DataFrame(m.close/updated.reference).cumprod()
    return updated, checks, changes


def reserve(m):
    new = copy(m)
    new.div = m.div.copy()
    i = list(m.days.strftime("%Y%m%d")).index(BONUS)
    j = list(m.codes).index(STOCK)
    require(abs(m.div[i, j]-.08) < 1e-9 and abs(m.split[i, j]-1.3) < 1e-9, "bonus or cash already changed")
    new.div[i, j] = .02
    return new


def materials(export=True):
    original, _, marks = load(PACK)
    actual, checks, changes = compare(original, marks)
    if export:
        save("sources", checks)
        save("changes", changes)
    print("sessions", len(checks), "traded", sum(r["matched"] for r in checks),
          "reference differences", len(changes), flush=True)
    return {"old": original, "ref": actual, "net": reserve(actual)}, marks


if __name__ == "__main__":
    materials()
