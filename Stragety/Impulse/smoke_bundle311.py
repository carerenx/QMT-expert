# -*- coding: utf-8 -*-
# python Stragety/Impulse/smoke_bundle311.py [--extra-python 解释器路径]。仅构造行情、临时目录与隔离标准库。
# 用实际打包脚本核对3万元模拟、完整和部分历史时钟、重启与股数。见V311.md。
from hashlib import sha256
import json
import os
import sys
import tempfile
import traceback
from types import ModuleType


HERE = os.path.dirname(os.path.abspath(__file__))


def proof(path, digest):
    with open(path, "rb") as handle:
        assert sha256(handle.read()).hexdigest() == digest
    base = ModuleType("smoke")
    base.__file__ = os.path.join(HERE, "smoke_native302.py")
    with open(base.__file__, "rb") as handle:
        script = handle.read()
    exec(compile(script, base.__file__, "exec"), base.__dict__)
    base.fixture.SOURCE = str(path)
    base.fixture.DIGEST = digest
    results = []
    for demo, expected in ((base.fixture.Demo, "ten"), (base.Mixed, "mixed")):
        with tempfile.TemporaryDirectory() as folder:
            desk = demo(folder)
            for t in (6, 33, 40, 41):
                desk.pulse(t)
            prior = desk.q.load_last(desk.day)
            assert prior["initial"] == 30000 and prior["capital"] == 30000
            assert prior["clock"]["origin"]["source"] == expected and prior["clock"]["qualified"]
            assert not prior["positions"] and len(prior["orders"]) == 5
            desk.reload()
            desk.pulse(41)
            assert desk.q.load_last(desk.day) == prior
            for t in (42, 43):
                desk.pulse(t)
            state = desk.q.load_last(desk.day)
            assert state["done"] and not state["missed"] and not state["halt"]
            assert sorted(state["positions"].values()) == [500]*5
            assert all(o["filled"] == o["final"] == 500 for o in state["orders"].values())
            html = desk.q.path_for(desk.day)[:-5]+".html"
            assert os.path.dirname(html) == os.path.join(folder, "Impulse302_3000000fen", "PAPER")
            with open(html, encoding="utf8") as handle:
                text = handle.read()
            assert "起始 30000.00 元" in text and text == desk.q.paper_page(state)
            results.append(dict(runtime=sys.version.split()[0], synthetic=True, origin=expected, cash=state["cash"],
                                initial=state["initial"], positions=" ".join(map(str, state["positions"].values())),
                                restart=True, digest=digest))
    return results


def test(extra):
    import csv
    from pathlib import Path
    import subprocess
    from paper_bundle311 import OUT, filename, publish, strategy
    from zipfile import ZipFile
    delivery = publish(OUT, 3000000)
    script = filename(3000000)+".py"
    with ZipFile(delivery) as z:
        source = z.read(script)
    assert source == strategy(3000000).encode()
    rows = []
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp).resolve()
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
    assert len({round(x["cash"], 6) for x in rows}) == 1
    print("verified", [(x["runtime"], x["origin"], x["cash"]) for x in rows])
    if extra:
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
