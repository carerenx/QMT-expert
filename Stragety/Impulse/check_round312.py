# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_round312.py。V312.md。本地分钟核验通过后，用替身行情逐日运行单轮包。
# 按V301核对首次确认日，按V310核对首轮和退出，重启验证结清后无再开。只读研究机数据。
import csv
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from zipfile import ZipFile

from bundle_round312 import OUT, build, filename, publish, tag, yuan
from check_native302 import Terminal, markets, read
from check_bundle311 import command, quantities


class Round(Terminal):
    def __init__(self, material, home, root, cents):
        self.cents = cents
        path = root/(filename(cents)+".py")
        self.code = compile(path.read_bytes(), path.name, "exec")
        super().__init__(*material, home)

    def attach(self):
        q = ModuleType("round312")
        exec(self.code, q.__dict__)
        assert q.NAME == tag(self.cents) and q.MODE == "PAPER" and q.INITIAL_CASH == self.cents/100
        q.os = self.fs
        q.ACTIONS = self.q.ACTIONS.copy()
        q._log = lambda msg: None
        q.observed_at = lambda: self.now
        self.q = q
        self.model = q
        q.init(self)


def unpack(folder, cents):
    root = folder/tag(cents)
    root.mkdir()
    raw = build(cents)
    with ZipFile(BytesIO(raw)) as z:
        names = [filename(cents)+".py", filename(cents)+".md", "Review312.pyz"]
        assert z.namelist() == names+["SHA256.txt"] and z.testzip() is None
        assert z.read("SHA256.txt") == "".join(sha256(z.read(n)).hexdigest()+"  "+n+"\n" for n in names).encode()
        for name in names:
            (root/name).write_bytes(z.read(name))
    assert "自检通过" in command(folder, root/names[0], "--check")
    return root


def play(material, roots, cents, start, kind, prior, cases):
    root = roots[cents]
    first = prior[kind+"_first"]
    row = cases[first, cents]
    direct = cases.get((start, cents))
    length = 12 if row["mode"] == "dip" else 3
    calls = 0
    fills = 0
    fees = 0.
    fourth = 0.
    missing = 0
    no_entry = []
    suppressed = []
    waiting_due = []
    retained = []
    with TemporaryDirectory() as temp:
        home = Path(temp).resolve()
        folder = home/tag(cents)/"PAPER"
        desk = Round(material, home, root, cents)
        if kind != "full":
            desk.keep = prior["dates"].split() if kind == "relevant" else []
        launch = desk.dates.index(start)
        enter = desk.dates.index(first)
        final = desk.dates.index(row["end"])
        assert launch <= enter < final <= desk.dates.index("20260728")
        for i in range(launch, final+1):
            s = desk.session(i)
            c = s["clock"]
            day = s["day"]
            assert desk.ledger.parent == folder and s["capital"] == cents/100
            page = desk.html.read_text(encoding="utf8")
            assert "起始 "+yuan(cents)+" 元" in page and ("首轮已结清" in page) == (i == final)
            assert (c["first"] or "") == (first if i >= enter else "")
            assert c["qualified"] == c["fresh"] == (i == enter) and s["settled"] == (i == final)
            assert c["origin"]["initial"] == list(map(int, prior[kind+"_states"].split()))
            orders = list(s["orders"].values())
            calls += len(orders)
            fills += sum(len(o["deals"]) for o in orders)
            fees += sum(o["fees"] for o in orders)
            offset = i-enter
            if offset < 0:
                assert s["phase"] == "wait" and s["cash"] == cents/100 and not orders
                assert not s["targets"] and not s["positions"] and not s["due"]
                if c["potential"] != "cash":
                    no_entry.append(day)
            elif offset < length:
                assert s["phase"] == "hold" and s["targets"] == row["names"].split()
                assert s["mode"] == row["mode"] and s["left"] == length-1-offset
                missing += 5-len(s["positions"])
                if offset == 0:
                    assert s["initial"] == cents/100 and not s["opening"]
                    batch = {o["code"]: o["qty"] for o in orders if o["start"] == 41 and o["side"] > 0}
                    assert quantities(s["targets"], batch) == row["request"]
                    assert quantities(s["targets"], s["positions"]) == row["first_qty"]
                    assert abs(cents/100-s["cash"]-float(row["first_spent"])) < 1e-5
                if offset == 3:
                    fourth = sum(o["gross"] for o in orders if o["side"] == 1)
                    assert s["refill"] == bool(int(row["signals"]))
                    assert abs(fourth-float(row["bought4"])) < 1e-5
                if offset == length-1:
                    assert quantities(s["targets"], s["positions"]) == row["final_qty"]
                    assert missing == int(row["missed"])
            else:
                assert s["phase"] == "exit" and all(o["side"] == -1 for o in orders)
                assert not s["targets"] and not s["refill"]
                if c["potential"] != "cash":
                    suppressed.append(day)
                if s["positions"]:
                    retained.append(day)
                elif s["due"]:
                    waiting_due.append(day)
            if start == "20230801" and cents == 3000000 and (i == launch or offset in (0, 2, 3, 11, 12)):
                preview = json.loads(command(home, root/"Review312.pyz"))
                assert (preview["net"] is not None) == s["settled"]
                (OUT/(day+".html")).write_text(page.replace("<main>", "<main><aside>历史模拟演示 · 无真实委托</aside>"),
                                                  encoding="utf8")
        assert len(desk.lookups) == 1 and s["settled"] and not s["due"] and not s["positions"]
        assert abs(s["cash"]-float(row["final_cash"])) < 1e-5 and abs(fees-float(row["fees"])) < 1e-5
        # Confirm the following trading day remains inert across a fresh process, including warm-up.
        before = {p.name: sha256(p.read_bytes()).digest() for p in folder.iterdir()}
        desk.attach()
        desk.prepare(final+1)
        for minute in (6, 33, 41, 111):
            desk.pulse(minute)
        assert desk.reads == 0 and desk.q._RUNTIME.get("done") == desk.dates[final+1]
        assert before == {p.name: sha256(p.read_bytes()).digest() for p in folder.iterdir()}
        result = json.loads(command(home, root/"Review312.pyz"))
        assert result["settled"] and result["start"] == start and result["end"] == row["end"]
        assert result["entered"]["day"] == first and result["entered"]["targets"] == row["names"].split()
        assert result["waiting"] == enter-launch and result["days"] == final-launch+1
        assert result["orders"] == calls and result["fills"] == fills and result["capital"] == cents/100
        assert abs(result["cash"]-s["cash"]) < 1e-5 and abs(result["fees"]-fees) < 1e-5
        if row["mode"] == "dip":
            assert abs(result["refill"]["fourth"]["gross"]-fourth) < 1e-5
        else:
            assert not result["refill"]
        if start == "20260709":
            wrong = {2652759: 2652760, 2652760: 2652759, 5000000: 3000000, 3000000: 5000000}[cents]
            assert start+".json" in command(home, roots[wrong]/"Review312.pyz", folder, good=False)
        return dict(start=start, cents=cents, history=kind, origin=c["origin"]["source"],
                    initial=" ".join(map(str, c["origin"]["initial"])), wait=enter-launch,
                    skipped=" ".join(no_entry), first=first, mode=row["mode"], names=row["names"],
                    count=row["first"], missed=missing, fourth=round(fourth, 6), end=row["end"],
                    suppressed=" ".join(suppressed), retained=" ".join(retained), receivable=" ".join(waiting_due),
                    days=final-launch+1, orders=calls, fills=fills, reloads=desk.reloads, fees=result["fees"],
                    cash=result["cash"], net=result["net"], direct_mode=direct["mode"] if direct else "",
                    direct_end=direct["end"] if direct else "", direct_net=direct["net"] if direct else "",
                    delta=round(result["net"]-float(direct["net"]), 6) if direct else "")


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    material = markets()
    OUT.mkdir(parents=True, exist_ok=True)
    rows = read("V310_paths.csv")
    cases = {(r["start"], round(float(r["cash"])*100)): r for r in rows}
    assert len(cases) == len(rows)
    priors = {r["start"]: r for r in read("V301_starts.csv")}
    starts = sorted(r["start"] for r in rows if r["cash"] == "50000.0" and r["kind"] == "fixed")
    assert len(starts) == 47
    plan = [(d, c, "full") for d in starts for c in (3000000, 5000000)]
    plan += [("20240208", 3000000, k) for k in ("full", "relevant", "daily")]
    plan += [(d, 1000000, "full") for d in ("20220422", "20220627")]
    plan += [("20260709", c, "full") for c in (2652759, 2652760)]
    with TemporaryDirectory() as tmp:
        roots = {c: unpack(Path(tmp).resolve(), c) for c in sorted({item[1] for item in plan})}
        output = []
        for start, cents, kind in plan:
            row = play(material, roots, cents, start, kind, priors[start], cases)
            output.append(row)
            if row["wait"] or len(output) % 10 == 0:
                print(len(output), start, cents, row["first"], row["end"], row["net"], flush=True)
        for cents in (3000000, 5000000):
            assert publish(OUT, cents).read_bytes() == build(cents)
    with (OUT/"rounds.csv").open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, list(output[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(output)
    print("matched", len(output))


if __name__ == "__main__":
    run()
