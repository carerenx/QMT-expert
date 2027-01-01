# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_cent304.py。见V304.md。只读两种解释器的复验结果与修正前后模拟记录。
import csv
from zipfile import ZipFile

from check_native302 import DIGEST
from review_native302 import examine
from paper_review296 import parse
from smoke_first303 import ORIGINAL
from summary303 import ROOT, VERSIONS, read

OUT = ROOT/"v304"
OLD = ROOT/"v303"/"original302"
NEW = ROOT/"v302"


def write(name, rows):
    with (OUT/(name+".csv")).open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def compare():
    rows = []
    for version in VERSIONS:
        old = read(ROOT/"v303", version)
        corrected = read(OUT, version)
        assert old["digest"] == ORIGINAL and corrected["digest"] == DIGEST
        assert old["synthetic"] == corrected["synthetic"] and all(r["at"] for r in corrected["synthetic"])
        errors = old["mismatch"]
        assert all(row["offset"] == 1 for row in errors)
        assert not corrected["mismatch"]
        rows.append(dict(runtime=version, requests=old["total"], price_cases=len(old["synthetic"]),
                         before=len(errors), before_signal=sum(x["category"] == "signal" for x in errors),
                         after=len(corrected["mismatch"]), before_script=ORIGINAL, after_script=DIGEST))
    write("runtime", rows)
    print("paired", rows[0]["before"], rows[1]["before"], "revised", sum(r["after"] for r in rows), flush=True)


def ledgers():
    for name in ("sessions.csv", "seeds.csv"):
        assert (OLD/name).read_bytes() == (NEW/name).read_bytes()
    with (NEW/"sessions.csv").open(encoding="utf8") as f:
        cases = list(csv.DictReader(f))
    summary = []
    for case in cases:
        stem = case["start"]+"_"+case["kind"]+".zip"
        before = None
        after = None
        count = 0
        with ZipFile(OLD/stem) as original, ZipFile(NEW/stem) as revised:
            assert sorted(original.namelist()) == sorted(revised.namelist())
            for name in sorted(original.namelist()):
                a = parse(original.read(name))
                b = parse(revised.read(name))
                assert examine(a, before) == examine(b, after)
                assert "reserve_unit" not in a["clock"] and b["clock"]["reserve_unit"] == "fen"
                assert a == dict(b, clock={k: v for k, v in b["clock"].items() if k != "reserve_unit"})
                before = a
                after = b
                count += 1
        assert count == int(case["days"])
        summary.append(dict(start=case["start"], kind=case["kind"], days=count,
                            ledger=case["ledger"], other_changes=0))
        print(stem, count, flush=True)
    assert sum(r["days"] for r in summary) == 1359
    write("ledgers", summary)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("need assertions")
    compare()
    ledgers()
