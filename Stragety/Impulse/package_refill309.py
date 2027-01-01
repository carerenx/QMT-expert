# -*- coding: utf-8 -*-
# python Stragety/Impulse/package_refill309.py。V309.md。生成离线只读程序并对照V305、V308留档。
import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED


HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]/"output"/"impulse"
OUT = BASE/"v309"
APP = OUT/"Refill309.pyz"


def package():
    with ZipFile(APP, "w") as z:
        for n in ("paper_clock289", "prior_clock290", "paper_review296", "review_native302", "refill_review309"):
            dest = "__main__.py" if n == "refill_review309" else n+".py"
            raw = (HERE/(n+".py")).read_bytes().replace(b"\r\n", b"\n")
            z.writestr(ZipInfo(dest), raw, compress_type=ZIP_DEFLATED)
    print("SHA256", sha256(APP.read_bytes()).hexdigest(), flush=True)


def command(folder, args, good=True):
    cmd = [sys.executable, "-I", "-B", "-S", "-X", "utf8", str(APP), str(folder)]+args
    run = subprocess.run(cmd, cwd=folder, capture_output=True, encoding="utf8")
    assert (run.returncode == 0) == good, run.stderr
    return run.stdout if good else run.stderr


def extract(z, folder, raw):
    assert len(raw) == 13 and raw[:8].isdigit() and raw.endswith(".json")
    (folder/raw).write_bytes(z.read(raw))


def audit(r):
    start = r["start"]
    with ZipFile(BASE/"v305"/(start+".zip")) as z, TemporaryDirectory() as temp:
        folder = Path(temp)
        files = sorted(z.namelist())
        for n in files[:3]:
            extract(z, folder, n)
        actual = json.loads(command(folder, ["--json"]))
        assert actual["checked"] == 3 and len(actual["reports"]) == 1
        third = actual["reports"][0]
        assert third["start"] == start and "fourth" not in third and third["qualified"]
        if start == "20251124":
            print(command(folder, []))
        extract(z, folder, files[3])
        complete = json.loads(command(folder, ["--json"]))
        value = complete["reports"][0]
        fourth = value.pop("fourth")
        assert value == third
        assert fourth["day"] == r["fourth"] and fourth["refill"] == (r["raised"] == "1")
        assert abs(fourth["gross"]-float(r["buy_fourth"])) < 1e-6
        assert abs(fourth["change"]-float(r["recovery"])) < 1e-7
        assert abs(round(fourth["closing"], 3)-fourth["closing"]) < 1e-9
        assert fourth["confirmed"] == (round(fourth["closing"], 3) >= value["above"])
        assert sum(x["after"] > 0 for x in fourth["stocks"]) == int(r["held_after"])
        assert sum(x["before"] > 0 for x in fourth["stocks"]) == int(r["held_before"])
        assert len(list(folder.iterdir())) == 4 and all((folder/n).read_bytes() == z.read(n) for n in files[:4])
        if start == "20251124":
            print(command(folder, []))
            extract(z, folder, files[4])
            assert not json.loads(command(folder, ["--json"]))["reports"]
            assert len(json.loads(command(folder, ["--json", "--all"]))["reports"]) == 1
            target = folder/files[3]
            changed = json.loads(target.read_bytes())
            changed["confirmed"] = not changed["confirmed"]
            target.write_text(json.dumps(changed), encoding="utf8")
            assert files[3] in command(folder, [], False)
        return dict(start=start, third=third["third"], below=third["below"], above=third["above"],
                    actual=round(fourth["closing"], 3), fourth=fourth["day"], confirmed=int(fourth["confirmed"]),
                    recovery=fourth["change"], refill=int(fourth["refill"]), increase=fourth["increased"],
                    new=fourth["new"], gross=fourth["gross"], fees=fourth["fees"],
                    closing_cash=round(fourth["cash"], 6))


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True)
    package()
    with (HERE/"V308_cases.csv").open(encoding="utf8") as f:
        items = [audit(r) for r in csv.DictReader(f) if r["rule"] == "original"]
    with ZipFile(BASE/"v302"/"20220104_original.zip") as z, TemporaryDirectory() as temp:
        folder = Path(temp)
        for n in z.namelist():
            extract(z, folder, n)
        full = json.loads(command(folder, ["--all", "--json"]))
        assert full["checked"] == 1105 and len(items) == len(full["reports"]) == 19
        for r, record in zip(items, full["reports"], strict=True):
            assert all(r[k] == record[k] for k in ("start", "third", "below", "above"))
            d = record["fourth"]
            assert r["recovery"] == d["change"] and r["refill"] == int(d["refill"])
            r.update(rolling_gross=d["gross"], rolling_fees=d["fees"], rolling_increase=d["increased"],
                     rolling_new=d["new"])
    with (OUT/"boundaries.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, list(items[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(items)
    print("verified", len(items), "pairs +", full["checked"], "rolling days")


if __name__ == "__main__":
    run()
