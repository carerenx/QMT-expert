# -*- coding: utf-8 -*-
# python Stragety/Impulse/replay318.py  本机先按V318.md生成行情包。仅离线模拟，无实盘入口。
# 原105，十点宽基急跌优先12日半预算、第4日确认加仓，急涨3日。两档连续及单轮，核对8种撮合。
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import tempfile

from check_bundle311 import Desk
from check_bundle311 import command
from check_bundle311 import filename
from check_bundle311 import unpack
from check_continuous315 import inspect
from check_round312 import Round
from check_round312 import unpack as unpack_round
import continuous315 as sim
from inputs318 import HERE
from inputs318 import OUT
from inputs318 import PACK
from inputs318 import load
from inputs318 import require
from paired_pool307 import Study


class Portfolio:
    # Only the opening accounting routine is needed. Study.__init__ reads prior studies.
    open = Study.open

    def __init__(self, m):
        self.m = m
        self.index = {c: j for j, c in enumerate(m.codes)}
        self.days = m.days.strftime("%Y%m%d").tolist()
        self.iso = m.days.strftime("%Y-%m-%d").tolist()
        self.events = Counter()


def save(path, rows):
    with path.open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def fingerprint(folder):
    paths = sorted(p for p in folder.iterdir() if p.is_file())
    return {p.name: sha256(p.read_bytes()).hexdigest() for p in paths}


def audit_day(day, simulated, actual, q, signal):
    assert actual["day"] == simulated["day"] == day
    assert actual["run"] == "PAPER" and not actual["clock"]["revision"]
    isolated = q.new_day(None, day, actual["dates"], actual["prior"], actual["snapshot"], {})
    ref = (isolated["mode"], isolated["targets"])
    assert ref == signal, (day, ref, signal)
    sim.match(simulated, actual)
    for key, order in simulated["orders"].items():
        other = actual["orders"][key]
        for field in ("fees", "gross"):
            assert abs(order[field]-other[field]) < 1e-6, (day, key, field)
    return ref


def verify_summaries(rows, name):
    # Read expected paths only after all account decisions and independent audits.
    with (HERE / ("V315_" + name + ".csv")).open(encoding="utf-8-sig") as stream:
        expected = [r for r in csv.DictReader(stream) if r["arm"] == "both"]
    keyed = {(r["cash"], r["scenario"]): r for r in expected}
    assert len(keyed) == len(expected) == len(rows) == 16
    for row in rows:
        previous = keyed.pop((str(row["cash"]), row["scenario"]))
        assert row.keys() == previous.keys()
        for label, value in row.items():
            assert str(value) == previous[label], (label, value, previous[label])
    assert not keyed


def continuous(material, work, capital, tape, signals):
    cents = capital * 100
    root = unpack(cents, work)
    source = (root / (filename(cents)+".py")).read_bytes()
    desk = Desk(material, work, source, cents)
    reference = {}
    for ix, i in enumerate(signals):
        s = desk.session(i)
        reference[i] = audit_day(desk.dates[i], tape[ix], s, desk.q, signals[i])
        if (ix+1) % 200 == 0:
            print(capital, "continuous", ix+1, s["day"], flush=True)
    assert len(desk.lookups) == 1 and len(reference) == len(tape) == 1105
    folder = desk.ledger.parent
    assert folder == root / "PAPER"
    before = fingerprint(folder)
    assert len(before) == 2*len(tape)
    review = json.loads(command(work, root / "Review311.pyz"))
    extra = json.loads(command(work, root / "Refill311.pyz", "--all", "--json"))
    assert before == fingerprint(folder)
    assert review["capital"] == extra["capital"] == capital
    assert review["start"] == sim.START and review["end"] == sim.END
    assert review["days"] == extra["checked"] == len(tape)
    assert abs(review["cash"]-tape[-1]["cash"]) < 1e-5 and tape[-1]["clear"]
    assert review["orders"] == sum(len(t["orders"]) for t in tape)
    assert review["fills"] == sum(len(o["deals"]) for t in tape for o in t["orders"].values())
    fourth = [t for t in tape if t["mode"] == "dip" and t["left"] == 8]
    assert len(fourth) == len(extra["reports"]) == 19
    for record, day in zip(extra["reports"], fourth, strict=True):
        check = record["fourth"]
        assert check["refill"] == day["refill"]
        gross = sum(o["gross"] for o in day["orders"].values() if o["side"] > 0)
        assert abs(check["gross"]-gross) < 1e-5
    summary = dict(kind="continuous", capital=capital, start=review["start"], end=review["end"],
                   days=review["days"], first=review["first"], orders=review["orders"],
                   fills=review["fills"], restarts=desk.reloads, fourth=len(fourth),
                   cash=review["cash"], net=round(review["cash"]-capital, 6),
                   code=sha256(source).hexdigest())
    return summary, reference


def first_round(material, work, capital, tape, signals):
    cents = capital * 100
    root = unpack_round(work, cents)
    desk = Round(material, work, root, cents)
    for ix, i in enumerate(signals):
        state = desk.session(i)
        if state["settled"]:
            break
    assert state["settled"] and desk.ledger.parent == root / "PAPER"
    before = fingerprint(desk.ledger.parent)
    assert len(before) == 2*(ix+1)
    desk.attach()
    desk.prepare(i+1)
    for minute in (6, 33, 41, 111):
        desk.pulse(minute)
    assert desk.reads == 0
    review = json.loads(command(work, root / "Review312.pyz"))
    assert before == fingerprint(desk.ledger.parent)
    assert review["days"] == ix+1 and review["capital"] == capital and review["settled"]
    assert review["start"] == sim.START and review["end"] == state["day"]
    first = review["entered"]["day"]
    assert first == state["clock"]["first"]
    for sim_day in tape[:ix+1]:
        native = json.loads((desk.ledger.parent / (sim_day["day"]+".json")).read_bytes())
        assert sim_day["day"] == native["day"]
        # The first confirmed round on this history has no immediate rollover.
        sim.match(sim_day, native)
    assert tape[ix]["clear"] and abs(review["cash"]-tape[ix]["cash"]) < 1e-5
    source = next(root.glob("*.py")).read_bytes()
    return dict(kind="first", capital=capital, start=review["start"], end=review["end"],
                days=review["days"], first=first, orders=review["orders"], fills=review["fills"],
                restarts=desk.reloads, fourth=int(review["refill"] is not None), cash=review["cash"],
                net=review["net"], code=sha256(source).hexdigest())


def run(path, destination):
    require(__debug__, "禁止关闭断言")
    data = load(path)
    material = data[:2]
    marks = data[2]
    desk = Portfolio(data[0])
    signals = sim.prepare(desk)
    print("verified input", len(desk.days), "sessions", len(signals), "decisions", flush=True)
    destination.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="replay_", dir=destination)).resolve()
    print("run folder", work, flush=True)
    summaries = []
    counts = []
    native = []
    for cash in sim.CAPITALS:
        for policy in sim.PLAN:
            key = (cash, policy.name, "both")
            tape = sim.replay(desk, marks, signals, cash, "both", policy)
            stats = sim.metrics(desk, marks, key, tape, len(tape)-1)[0]
            if policy.name == "base":
                native.append(first_round(material, work, cash, tape, signals))
                print(cash, "first round", native[-1]["end"], flush=True)
                checked = continuous(material, work, cash, tape, signals)
                native.append(checked[0])
                reference = checked[1]
            counts.append(inspect(stats, tape, desk, marks, reference))
            summaries.append(stats)
            print(cash, policy.name, "verified", flush=True)
    verify_summaries(summaries, "summary")
    verify_summaries(counts, "checked")
    save(work / "native.csv", native)
    save(work / "summary.csv", summaries)
    save(work / "checked.csv", counts)
    print("PASS", work, flush=True)
    return work


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="离线复现V311与V312并核对双方向成交压力")
    parser.add_argument("--market", type=Path, default=PACK)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    run(args.market, args.out)
