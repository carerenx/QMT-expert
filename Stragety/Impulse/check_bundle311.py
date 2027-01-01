# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_bundle311.py。V311.md。本机一分钟历史、替身行情、临时日账与隔离解释器。
# 核对自定义本金模拟和V310的首轮路径，续开时另计。复核脚本不调用交易账户。
import csv
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import ModuleType
from zipfile import ZipFile

from check_native302 import Terminal, markets, read
from paper_bundle311 import OUT, build, filename, publish, tag, yuan


class Desk(Terminal):
    def __init__(self, material, root, source, cents):
        self.cents = cents
        self.code = compile(source, filename(cents)+".py", "exec")
        super().__init__(*material, root)

    def attach(self):
        fresh = ModuleType("paper311")
        exec(self.code, fresh.__dict__)
        assert fresh.MODE == "PAPER" and fresh.NAME == tag(self.cents) and fresh.INITIAL_CASH == self.cents/100
        fresh.os = self.fs
        fresh.ACTIONS = self.q.ACTIONS.copy()
        fresh._log = lambda message: None
        fresh.observed_at = lambda: self.now
        self.q = fresh
        self.model = fresh
        self.q.init(self)


def command(folder, script, *args, good=True):
    env = dict(os.environ, USERPROFILE=str(folder), HOME=str(folder))
    cmd = [sys.executable, "-I", "-B", "-S", "-X", "utf8", str(script), *map(str, args)]
    result = subprocess.run(cmd, cwd=folder, env=env, encoding="utf8", capture_output=True)
    assert (result.returncode == 0) == good, (result.stdout[:250], result.stderr[-520:])
    return result.stdout if good else result.stderr


def unpack(cents, work):
    raw = build(cents)
    root = work/tag(cents)
    root.mkdir()
    with ZipFile(BytesIO(raw)) as z:
        names = [filename(cents)+".py", filename(cents)+".md", "Review311.pyz", "Refill311.pyz"]
        assert z.namelist() == names+["SHA256.txt"] and z.testzip() is None
        assert z.read("SHA256.txt") == "".join(sha256(z.read(n)).hexdigest()+"  "+n+"\n" for n in names).encode()
        for n in names:
            (root/n).write_bytes(z.read(n))
    assert "自检通过" in command(work, root/names[0], "--check")
    return root


def quantities(codes, pos):
    return " ".join(str(pos.get(c, 0)) for c in codes)


def replay(material, root, row, other, wrong=None):
    cents = round(float(row["cash"])*100)
    start = row["start"]
    length = 12 if row["mode"] == "dip" else 3
    rolling = other["obstacle"] == "next"
    code = (root/(filename(cents)+".py")).read_bytes()
    with TemporaryDirectory() as temp:
        work = Path(temp).resolve()
        desk = Desk(material, work, code, cents)
        first = desk.dates.index(start)
        folder = work/tag(cents)/"PAPER"
        calls = 0
        fills = 0
        fees = 0.
        fourth = 0.
        missing = 0
        changed = 0
        scheduled = None
        for i in range(first, desk.dates.index("20260728")+1):
            state = desk.session(i)
            offset = i-first
            assert desk.ledger.parent == folder and state["capital"] == cents/100
            assert "起始 "+yuan(cents)+" 元" in desk.html.read_text(encoding="utf8")
            orders = list(state["orders"].values())
            calls += len(orders)
            fills += sum(len(o["deals"]) for o in orders)
            fees += sum(o["fees"] for o in orders)
            if offset < length:
                assert state["targets"] == row["names"].split() and state["mode"] == row["mode"]
                assert state["left"] == length-1-offset
                missing += 5-len(state["positions"])
                if offset == 0:
                    assert state["clock"]["qualified"] and state["initial"] == cents/100
                    batch = {o["code"]: o["qty"] for o in orders if o["start"] == 41 and o["side"] > 0}
                    assert quantities(state["targets"], batch) == row["request"]
                    assert quantities(state["targets"], state["positions"]) == row["first_qty"]
                    assert abs(cents/100-state["cash"]-float(row["first_spent"])) < 1e-5
                if offset == 3:
                    fourth = sum(o["gross"] for o in orders if o["side"] == 1)
                    assert state["refill"] == bool(int(row["signals"]))
                    assert abs(fourth-float(row["bought4"])) < 1e-5
                if offset == length-1:
                    assert quantities(state["targets"], state["positions"]) == row["final_qty"]
                    assert missing == int(row["missed"])
                    scheduled = state["positions"].copy()
            else:
                if offset == length:
                    assert state["day"] == other["expected"] and bool(state["clock"]["fresh"]) == rolling
                    changed = int(state["clock"]["fresh"])
                if not state["positions"] and not state["due"] and not state["targets"]:
                    break
        assert not state["positions"] and not state["due"] and not state["targets"]
        assert scheduled is not None and len(desk.lookups) == 1
        if not rolling:
            assert state["day"] == row["end"]
            assert abs(float(row["final_cash"])-state["cash"]) < 1e-5
            assert abs(float(row["fees"])-fees) < 1e-5
        review = json.loads(command(work, root/"Review311.pyz"))
        assert review["capital"] == cents/100 and review["start"] == start and review["end"] == state["day"]
        assert review["orders"] == calls and review["fills"] == fills and review["days"] == offset+1
        assert abs(review["cash"]-state["cash"]) < 1e-5
        report = json.loads(command(work, root/"Refill311.pyz", "--json", "--all"))
        assert report["capital"] == cents/100 and report["checked"] == offset+1
        if length == 12:
            assert len(report["reports"]) == 1
            d = report["reports"][0]["fourth"]
            assert d["refill"] == bool(int(row["signals"])) and abs(d["gross"]-fourth) < 1e-5
        else:
            assert report["reports"] == []
        if wrong:
            for app, extra in (("Review311.pyz", []), ("Refill311.pyz", ["--all"])):
                assert start+".json" in command(work, wrong/app, folder, *extra, good=False)
            original = desk.ledger.read_bytes()
            tampered = json.loads(original)
            tampered["capital"] += .01
            desk.ledger.write_text(json.dumps(tampered), encoding="utf8")
            try:
                for app in ("Review311.pyz", "Refill311.pyz"):
                    assert desk.ledger.name in command(work, root/app, good=False)
            finally:
                desk.ledger.write_bytes(original)
        return dict(start=start, mode=row["mode"], cents=cents, kind=row["kind"], days=offset+1,
                    first=row["first"], end_count=len(scheduled), fourth=round(fourth, 6), rolled=changed,
                    orders=calls, fills=fills, reloads=desk.reloads, fees=round(fees, 6),
                    stop_day=row["end"], stop_cash=row["final_cash"], end=state["day"], cash=round(state["cash"], 6))

def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    material = markets()
    prior = {r["start"]: r for r in read("V306_rounds.csv")}
    cases = read("V310_paths.csv")
    chosen = [r for r in cases if r["kind"] == "fixed" and r["cash"] == "30000.0" and r["qualified"] == "1"]
    more = [r for r in cases if r["start"] == "20260709" and
            (r["kind"] in ("below", "at") or (r["kind"] == "fixed" and r["cash"] == "50000.0"))]
    assert len(chosen) == 41 and len(more) == 3
    output = []
    with TemporaryDirectory() as temp:
        folder = Path(temp).resolve()
        roots = {}
        for cents in (3000000, 5000000, 2652759, 2652760):
            roots[cents] = unpack(cents, folder)
        assert build(3000000) == publish(OUT, 3000000).read_bytes()
        for r in more+chosen:
            cents = round(float(r["cash"])*100)
            wrong = None
            if r["start"] == "20260709":
                key = {3000000: 5000000, 5000000: 3000000, 2652759: 2652760, 2652760: 2652759}[cents]
                wrong = roots[key]
            row = replay(material, roots[cents], r, prior[r["start"]], wrong)
            output.append(row)
            print(len(output), row["start"], row["days"], row["rolled"], flush=True)
    with (OUT/"sessions.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, list(output[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(output)


if __name__ == "__main__":
    run()
