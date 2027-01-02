# -*- coding: utf-8 -*-
# python Stragety/Impulse/runtime337.py [--extra-python 离线解释器路径]。见V337.md。
# 仅验证精算包的初始配置和首批申请。42个交易日两档金额及3个临界金额各三点，无交易接口。
import argparse
from hashlib import sha256
import json
import os
import sys
from types import ModuleType


def probe(folder):
    with open(os.path.join(folder, "cases.json"), "rb") as handle:
        cases = json.load(handle)
    summary = []
    for group in cases:
        cents = group["cents"]
        with open(os.path.join(folder, group["file"]), "rb") as handle:
            code = handle.read()
        assert sha256(code).hexdigest() == group["digest"]
        q = ModuleType("offline")
        exec(compile(code, group["file"], "exec"), q.__dict__)
        assert q.NAME == group["name"] and q.MODE == "PAPER"
        assert q.CAPITAL_FEN == cents and q.INITIAL_CASH == cents/100
        results = []
        for row in group["cases"]:
            day = row["day"]
            quotes = row["quotes"]
            state = dict(day=day, exposure=.5 if row["mode"] == "dip" else 1.,
                         targets=row["targets"], opening={}, positions={}, orders={},
                         refill=False, exhausted=[], halt=False, last=40, phase="hold",
                         clock=dict(first=day), refs={c: v["ref"] for c, v in quotes.items()})
            orders = q.propose(state, 41, quotes, q.INITIAL_CASH, {})
            got = dict.fromkeys(quotes, 0)
            assert len(orders) == len({o["code"] for o in orders})
            got.update({o["code"]: o["qty"] for o in orders})
            assert got == row["expected"], (day, cents, got)
            results.append([day, got])
        digest = sha256(json.dumps(results, sort_keys=True).encode("ascii")).hexdigest()
        summary.append(dict(runtime=sys.version.split()[0], cents=cents, days=len(results),
                            archive=group["archive"], proposals=digest))
    with open(os.path.join(folder, "results.json"), "w", encoding="ascii") as handle:
        json.dump(summary, handle)


def groups(directory):
    from zipfile import ZipFile
    from bundle_round312 import filename
    from check_lots333 import inputs
    from exact337 import identity, OUT, publish
    from lots333 import Lots
    from paired_pool307 import read
    boundaries = {r["start"]: round(float(r["cash"])*100) for r in read("V333_differences.csv")
                  if r["model"] == "V312"}
    fixed = (3000000, 5000000)
    by_cash = {}
    for day, mode, quotes, parsed in inputs():
        amounts = list(fixed)
        if day in boundaries:
            amounts.extend(boundaries[day]+n for n in (-1, 0, 1))
        lots = Lots(mode, parsed, "base")
        for cents in amounts:
            by_cash.setdefault(cents, []).append(dict(day=day, mode=mode, quotes=quotes, targets=list(quotes),
                                                       expected=lots.interval(cents)[2]))
    assert len(by_cash) == 11 and sum(map(len, by_cash.values())) == 93
    cases = []
    for cents, rows in sorted(by_cash.items()):
        archive = publish(OUT if cents in fixed else directory, cents)
        file = filename(cents)+".py"
        with ZipFile(archive) as z:
            source = z.read(file)
            assert z.testzip() is None
        (directory/file).write_bytes(source)
        cases.append(dict(cents=cents, name=identity(cents), file=file, digest=sha256(source).hexdigest(),
                          cases=rows, archive=sha256(archive.read_bytes()).hexdigest()))
    (directory/"cases.json").write_text(json.dumps(cases, allow_nan=False), encoding="ascii")


def run(extra):
    from pathlib import Path
    import subprocess
    from tempfile import TemporaryDirectory
    from exact337 import OUT
    from reference331 import save
    runtimes = [sys.executable]
    if extra:
        runtimes.append(str(Path(extra).resolve(strict=True)))
    rows = []
    with TemporaryDirectory() as tmp:
        directory = Path(tmp).resolve()
        groups(directory)
        for runtime in runtimes:
            target = directory/"results.json"
            cmd = [runtime, "-I", "-B", "-S", str(Path(__file__).resolve()), "--probe", str(directory)]
            check = subprocess.run(cmd, cwd=directory, capture_output=True, timeout=90)
            if check.returncode or not target.is_file():
                raise RuntimeError(check.stderr[-600:])
            data = json.loads(target.read_bytes())
            target.unlink()
            assert len(data) == 11 and sum(r["days"] for r in data) == 93
            if rows:
                assert [dict(x, runtime="") for x in data] == [dict(x, runtime="") for x in rows]
            rows.extend(data)
            print(data[0]["runtime"], "93/93")
    if extra:
        save("runtime", rows, OUT)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    parser = argparse.ArgumentParser()
    parser.add_argument("--extra-python")
    parser.add_argument("--probe", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.probe:
        probe(args.probe)
    else:
        run(args.extra_python)
