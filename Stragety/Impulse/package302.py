# -*- coding: utf-8 -*-
# python Stragety/Impulse/package302.py。见V302.md。打包独立只读复核命令，核实历史演示与脚本。
import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1]/"output"/"impulse"/"v302"
SOURCE = HERE.parent/"MyPy-Q"/"QMT_宽基脉冲_v302_逐日计时模拟.py"
APP = OUT/"Review302.pyz"


def put(z, name, raw):
    z.writestr(ZipInfo(name), raw, compress_type=ZIP_DEFLATED)


def package():
    with ZipFile(APP, "w") as z:
        for name in ("paper_clock289.py", "prior_clock290.py", "paper_review296.py", "review_native302.py"):
            dest = "__main__.py" if name == "review_native302.py" else name
            put(z, dest, (HERE/name).read_bytes().replace(b"\r\n", b"\n"))
    print("review", sha256(APP.read_bytes()).hexdigest(), flush=True)


def audit():
    with (OUT/"sessions.csv").open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 9
    for row in rows:
        stem = row["start"]+"_"+row["kind"]
        with ZipFile(OUT/(stem+".zip")) as z, TemporaryDirectory() as temp:
            folder = Path(temp)
            names = sorted(z.namelist())
            assert len(set(names)) == len(names) == int(row["days"])
            for n in names:
                assert len(n) == 13 and n[:8].isdigit() and n.endswith(".json")
                (folder/n).write_bytes(z.read(n))
            run = subprocess.run([sys.executable, "-I", "-B", "-S", "-X", "utf8", str(APP), str(folder)],
                                 cwd=temp, capture_output=True, encoding="utf8")
            assert run.returncode == 0, run.stderr
            result = json.loads(run.stdout)
            for k in ("days", "orders", "fills", "start", "end", "cash", "first"):
                assert str(result[k]) == row[k], k
            assert " ".join(result["needed"]) == row["needed"] and " ".join(result["used"]) == row["used"]
            assert sorted(p.name for p in folder.iterdir()) == names
            assert all((folder/n).read_bytes() == z.read(n) for n in names)
            print(stem, "passed", result["days"], flush=True)


def deliver():
    files = {p.name: p.read_bytes().replace(b"\r\n", b"\n") for p in
             [SOURCE, SOURCE.with_suffix(".md"), HERE/"V302.md", HERE/"V302_sessions.csv", HERE/"V302_seeds.csv",
              HERE/"V304.md", HERE/"V304_runtime.csv", HERE/"V304_ledgers.csv"]}
    files[APP.name] = APP.read_bytes()
    for kind in ("daily", "related"):
        page = OUT/("20240219_"+kind+".html")
        files["demo/"+page.name] = page.read_bytes()
        assert "历史模拟演示" in files["demo/"+page.name].decode("utf8")
    files["SHA256.txt"] = "".join(sha256(v).hexdigest()+"  "+k+"\n" for k, v in files.items()).encode()
    dest = OUT/"QMT_Pulse105_V302_PAPER.zip"
    with ZipFile(dest, "w") as z:
        for key, data in files.items():
            put(z, key, data)
    with ZipFile(dest) as z, TemporaryDirectory() as temp:
        assert z.testzip() is None and set(z.namelist()) == set(files)
        assert all(z.read(k) == content for k, content in files.items())
        script = Path(temp)/SOURCE.name
        script.write_bytes(z.read(script.name))
        subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "utf8", str(script), "--check"],
                       cwd=temp, check=True)
    print(dest.name, len(files), sha256(dest.read_bytes()).hexdigest())


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    package()
    audit()
    deliver()
