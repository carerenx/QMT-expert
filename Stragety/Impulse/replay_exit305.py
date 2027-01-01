# -*- coding: utf-8 -*-
# python Stragety/Impulse/replay_exit305.py。V305.md。按原105股47个既有信号分别启动空仓五万元模拟。
# 每次保持V302原日历和换仓，持有期后首次日终空仓且无应收时停，最晚2026-07-28。只用本机分钟。
from hashlib import sha256
import json
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from check_native302 import Terminal, markets, read
from main_data import ROOT
from review_native302 import examine, parse

OUT = ROOT/"v305"
OLD = ROOT/"v302"/"20220104_original.zip"


def compact(s, previous):
    examine(s, previous)
    assert s["clock"]["reserve_unit"] == "fen" and not s["clock"]["revision"]
    assert s["done"] and all(o["final"] == o["filled"] for o in s["orders"].values())
    flags = s["clock"]
    result = {k: s[k] for k in ("day", "mode", "left", "initial", "opening", "positions",
                                 "cash", "due", "targets", "confirmed", "refill", "actions")}
    result.update(first=flags["fresh"], qualified=flags["qualified"], before=flags["before"])
    result["orders"] = [{k: o[k] for k in ("code", "start", "side", "qty", "filled", "gross", "fees", "deals")}
                        for o in s["orders"].values()]
    return result


def original():
    previous = None
    days = []
    with ZipFile(OLD) as z:
        for name in sorted(z.namelist()):
            s = parse(z.read(name))
            assert name == s["day"]+".json"
            days.append(compact(s, previous))
            previous = s
    assert len(days) == 1105 and days[0]["day"] == "20220104" and days[-1]["day"] == "20260728"
    return days


def signal_map():
    rows = read("V303_cases.csv")
    events = {r["day"].replace("-", ""): r for r in rows if r["category"] == "signal"}
    assert len(events) == 47
    return events


def first_batch(state, event):
    assert state["day"] == event["day"].replace("-", "")
    assert state["opening"] == {} and state["initial"] == 50000 and state["first"]
    assert state["targets"] == event["names"].split() and state["mode"] == event["side"]
    batch = {r["code"]: r["qty"] for r in state["orders"] if r["side"] == 1 and r["start"] == 41}
    assert [batch.get(c, 0) for c in state["targets"]] == [int(v) for v in event["fixed_qty"].split()]


def clear(state):
    return not state["positions"] and not state["due"]


def replay(material, rows, k, event):
    start = rows[k]["day"]
    length = 1+rows[k]["left"]
    assert length == (12 if rows[k]["mode"] == "dip" else 3)
    previous = None
    evidence = []
    with TemporaryDirectory() as temp, ZipFile(OUT/(start+".zip"), "w", compression=ZIP_DEFLATED,
                                                compresslevel=1) as z:
        desk = Terminal(*material, temp)
        begin = desk.dates.index(start)
        for diff, base in enumerate(rows[k:]):
            current = desk.session(begin+diff)
            raw = desk.ledger.read_bytes()
            assert parse(raw) == current
            row = compact(current, previous)
            assert all(row[name] == base[name] for name in ("day", "mode", "targets", "left", "first"))
            if diff == 0:
                first_batch(row, event)
            z.writestr(desk.ledger.name, raw)
            evidence.append(dict(day=row["day"], digest=sha256(raw).hexdigest()))
            previous = current
            if diff >= length and clear(row):
                break
        assert len(desk.lookups) == 1
    return evidence


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    material = markets()
    OUT.mkdir(exist_ok=True)
    rows = original()
    events = signal_map()
    assert [r["day"] for r in rows if r["first"]] == list(events)
    proof = {}
    for i, row in enumerate(rows):
        if row["first"]:
            start = row["day"]
            group = replay(material, rows, i, events[start])
            print(len(proof)+1, start, "through", group[-1]["day"], len(group), flush=True)
            proof[start] = group
    (OUT/"proof.json").write_text(json.dumps(proof, sort_keys=True), encoding="utf8")


if __name__ == "__main__":
    run()
