# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_exit305.py。先运行 replay_exit305.py。见V305.md。逐日模拟账只读。
# 原日历持有期后首个日终空仓和无应收日分别计算。连续账与独立五万元空仓逐轮配对，不拼接收益。
import csv
from hashlib import sha256
import json
from zipfile import ZipFile

from replay_exit305 import OUT, clear, compact, first_batch, original, signal_map
from review_native302 import parse


def codes(items):
    return " ".join(sorted(items))


def stocks(positions):
    return " ".join(c+"="+str(v) for c, v in sorted(positions.items()))


def read_one(start, proof, event):
    rows = []
    previous = None
    with ZipFile(OUT/(start+".zip")) as z:
        assert z.namelist() == [p["day"]+".json" for p in proof] == sorted(set(z.namelist()))
        for name, item in zip(z.namelist(), proof, strict=True):
            raw = z.read(name)
            assert sha256(raw).hexdigest() == item["digest"]
            state = parse(raw)
            assert state["day"] == item["day"]
            rows.append(compact(state, previous))
            previous = state
    first_batch(rows[0], event)
    return rows


def tail(sequence, length):
    if len(sequence) <= length:
        return sequence
    for i in range(length, len(sequence)):
        if clear(sequence[i]):
            return sequence[:i+1]
    return sequence


def cause(r):
    if not r["positions"]:
        return "due" if r["due"] else "flat"
    old = set(r["positions"])-set(r["targets"])
    if old:
        return "old"
    return "next"


def detail(start, kind, i, row, names, length):
    orders = row["orders"]
    buying = sum(x["gross"]+x["fees"] for x in orders if x["side"] > 0)
    selling = sum(x["gross"]-x["fees"] for x in orders if x["side"] < 0)
    return dict(start=start, kind=kind, seq=i+1, day=row["day"], mode=row["mode"], left=row["left"],
                opening=stocks(row["opening"]), begin_cash=round(row["initial"], 6), refill=int(row["refill"]),
                buy=round(buying, 6), sell=round(selling, 6), positions=stocks(row["positions"]),
                cash=round(row["cash"], 6), due=round(sum(row["due"].values()), 6),
                held=len(names & set(row["positions"])), missing=codes(names-set(row["positions"])),
                remaining_old=codes(set(row["positions"])-set(row["targets"])), reason="holding" if i < length else cause(row))


def measure(kind, path, event):
    initial = path[0]
    start = initial["day"]
    names = set(initial["targets"])
    length = initial["left"]+1
    assert len(names) == 5 and initial["first"] and length in (3, 12) and len(path) > length
    period = path[:length]
    assert [x["left"] for x in period] == list(reversed(range(length)))
    assert all(r["targets"] == initial["targets"] and r["mode"] == initial["mode"] for r in period)
    check = path[length]
    assert check["first"] or check["mode"] == "cash"
    counts = [len(names.intersection(r["positions"])) for r in period]
    bought = next((r["day"] for r, count in zip(period, counts) if count == 5), "")
    refill = [r for r in period if r["refill"]]
    assert not refill or (len(refill) == 1 and length == 12 and period[3]["day"] == refill[0]["day"])
    flat = next((j for j in range(length, len(path)) if not path[j]["positions"]), None)
    settled = len(path)-1 if clear(path[-1]) else None
    assert not any(clear(r) for r in path[length:-1])
    first_same = names.intersection(initial["opening"])
    exits = set(initial["opening"])-names
    batch = 60 if exits else 41
    requests = {r["code"]: r["qty"] for r in initial["orders"] if r["side"] == 1 and r["start"] == batch}
    return dict(start=start, kind=kind, mode=initial["mode"], qualified=int(initial["qualified"]),
                before=" ".join(map(str, initial["before"])), targets=" ".join(initial["targets"]),
                start_cash=round(initial["initial"], 6), existing=stocks(initial["opening"]),
                keep=codes(first_same), switch=codes(exits), independent_cents=event["min_cents"],
                requested=stocks(requests), first_positions=stocks(initial["positions"]), seats=counts[0],
                first_complete=bought, missed=sum(5-x for x in counts), refill=refill[0]["day"] if refill else "",
                period_end=period[-1]["day"], end_seats=counts[-1], expected=check["day"],
                next_mode=check["mode"], obstacle=cause(check), overlap=codes(names & set(check["targets"])),
                unexited=codes(set(check["positions"])-set(check["targets"])),
                due_at_exit=round(sum(check["due"].values()), 6),
                next_starts=" ".join(r["day"] for r in path[length:] if r["first"]),
                flat=path[flat]["day"] if flat is not None else "", flat_extra=flat-length if flat is not None else "",
                clear=path[-1]["day"] if settled is not None else "",
                clear_extra=settled-length if settled is not None else "", paths=len(path),
                end_cash=round(path[-1]["cash"], 6) if settled is not None else "",
                outstanding=codes(path[-1]["positions"]), receivable=round(sum(path[-1]["due"].values()), 6))


def save(name, rows):
    with (OUT/(name+".csv")).open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    baseline = original()
    events = signal_map()
    proof = json.loads((OUT/"proof.json").read_bytes())
    assert list(proof) == list(events)
    results = []
    samples = []
    for k, base in enumerate(baseline):
        if not base["first"]:
            continue
        start = base["day"]
        event = events[start]
        fresh = read_one(start, proof[start], event)
        for i, row in enumerate(fresh):
            assert all(row[field] == baseline[k+i][field] for field in ("day", "mode", "targets", "left"))
        assert fresh == tail(fresh, 1+base["left"])
        for kind, path in (("reset", fresh), ("continuous", tail(baseline[k:], 1+base["left"]))):
            result = measure(kind, path, event)
            results.append(result)
            if not result["clear"]:
                assert path[-1]["day"] == baseline[-1]["day"]
            for i, r in enumerate(path):
                samples.append(detail(start, kind, i, r, set(base["targets"]), base["left"]+1))
    assert len(results) == 94
    save("rounds", results)
    save("timeline", samples)
    print("read", len(results), len(samples), "daily records including overlap")
    for kind in ("reset", "continuous"):
        for side in ("dip", "jump"):
            part = [r for r in results if r["kind"] == kind and r["mode"] == side]
            print(kind, side, len(part), "first", sum(r["seats"] == 5 for r in part),
                  "missing", sum(r["missed"] for r in part), "fully settled on expected",
                  sum(r["clear_extra"] == 0 for r in part))


if __name__ == "__main__":
    run()
