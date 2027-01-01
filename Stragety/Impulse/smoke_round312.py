# -*- coding: utf-8 -*-
# python Stragety/Impulse/smoke_round312.py [--extra-python 解释器路径]。见V312.md。
# 标准库、合成行情和临时日账，重复急涨时核对一次进场、只卖、结清后重启。
from datetime import timedelta
from hashlib import sha256
import json
import os
import sys
import tempfile
import traceback
from types import ModuleType


HERE = os.path.dirname(os.path.abspath(__file__))


def fixtures(path, digest):
    base = ModuleType("base")
    base.__file__ = os.path.join(HERE, "smoke_native302.py")
    with open(base.__file__, "rb") as handle:
        exec(compile(handle.read(), base.__file__, "exec"), base.__dict__)
    base.fixture.SOURCE = str(path)
    base.fixture.DIGEST = digest
    return base


def following(desk):
    desk.date += timedelta(days=1)
    while desk.date.weekday() >= 5:
        desk.date += timedelta(days=1)
    desk.day = desk.date.strftime("%Y%m%d")
    desk.calendar = desk.calendar[1:]+[desk.day]
    desk.reload()


def simulate(desk):
    for t in (6, 33, 40, 41):
        desk.pulse(t)
    saved = desk.q.load_last(desk.day)
    desk.reload()
    desk.pulse(41)
    assert desk.q.load_last(desk.day) == saved
    for t in range(42, 112):
        if desk.q.load_last(desk.day)["done"]:
            break
        desk.pulse(t)
    state = desk.q.load_last(desk.day)
    assert state["done"] and not state["missed"] and not state["halt"]
    return state


def proof(path, digest):
    base = fixtures(path, digest)
    results = []
    for demo, source in ((base.fixture.Demo, "ten"), (base.Mixed, "mixed")):
        with tempfile.TemporaryDirectory() as folder:
            desk = demo(folder)
            first = simulate(desk)
            assert first["capital"] == 30000 and first["clock"]["qualified"]
            assert first["clock"]["origin"]["source"] == source and first["phase"] == "hold"
            assert sorted(first["positions"].values()) == [500]*5
            for left in (1, 0):
                following(desk)
                held = simulate(desk)
                assert held["left"] == left and not held["settled"] and not held["orders"]
            following(desk)
            closed = simulate(desk)
            assert closed["settled"] and closed["phase"] == "exit" and not closed["positions"]
            assert closed["clock"]["potential"] == "jump" and not closed["clock"]["fresh"]
            assert len(closed["orders"]) == 5 and all(o["side"] < 0 for o in closed["orders"].values())
            html = desk.q.path_for(desk.day)[:-5]+".html"
            with open(html, encoding="utf8") as handle:
                assert "首轮已结清" in handle.read()
            following(desk)
            for t in (6, 33, 41):
                desk.pulse(t)
            assert not os.path.exists(desk.q.path_for(desk.day)) and desk.q.load_last(desk.day) == closed
            results.append(dict(runtime=sys.version.split()[0], origin=source, synthetic=True, digest=digest,
                                first=first["day"], exit=closed["day"], no_restart=desk.day,
                                buy=len(first["orders"]), sell=len(closed["orders"]), cash=round(closed["cash"], 6)))
    return results


def test(extra):
    import csv
    from pathlib import Path
    import subprocess
    from bundle_round312 import OUT, filename, publish, strategy
    from zipfile import ZipFile
    rows = []
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp).resolve()
        delivery = publish(folder, 3000000)
        script = filename(3000000)+".py"
        with ZipFile(delivery) as z:
            source = z.read(script)
        assert source == strategy(3000000).encode()
        path = folder/script
        path.write_bytes(source)
        runs = [sys.executable]
        if extra:
            runs.append(str(Path(extra).resolve(strict=True)))
        for index, runtime in enumerate(runs):
            target = folder/("proof"+str(index)+".json")
            cmd = [runtime, "-I", "-B", "-S", str(Path(__file__).resolve()), "--verify",
                   str(path), sha256(source).hexdigest(), str(target)]
            result = subprocess.run(cmd, cwd=folder, capture_output=True)
            assert target.is_file(), result.stderr[-500:]
            data = json.loads(target.read_text(encoding="ascii"))
            if result.returncode or "error" in data:
                raise RuntimeError(data)
            rows.extend(data)
    assert len({r["cash"] for r in rows}) == 1
    print("verified", [(x["runtime"], x["origin"], x["cash"]) for x in rows])
    if extra:
        OUT.mkdir(parents=True, exist_ok=True)
        with (OUT/"runtime.csv").open("w", encoding="utf8", newline="") as f:
            writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    if len(sys.argv) == 5 and sys.argv[1] == "--verify":
        try:
            reports = proof(sys.argv[2], sys.argv[3])
        except Exception:
            reports = dict(error=traceback.format_exc())
        with open(sys.argv[4], "x", encoding="ascii") as f:
            json.dump(reports, f)
        sys.exit(int("error" in reports))
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--extra-python")
    test(parser.parse_args().extra_python)
