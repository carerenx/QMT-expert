# -*- coding: utf-8 -*-
# python Stragety/Impulse/coverage314.py。V314.md。只读本机V64分钟文件中原共同区间之后的时标。
# 检查能否另取一段冻结后历史作独立验证。仅盘点缓存，不能用行数推断历史完整。
import csv
from datetime import datetime
from pathlib import Path

import pyarrow.parquet as pq


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]/"output"/"impulse"
CUTOFF = datetime(2026, 8, 7)


def scan():
    with (HERE/"original105.csv").open(encoding="utf-8-sig") as f:
        names = sorted(r["code"] for r in csv.DictReader(f))
    assert len(set(names)) == len(names) == 105
    rows = []
    for folder in ("data", "raw"):
        for code in names+(["510300"] if folder == "data" else []):
            path = ROOT/"v64"/folder/(code+".pq")
            if not path.is_file():
                rows.append(dict(folder=folder, code=code, found=0, after="", first="", last=""))
                continue
            times = pq.read_table(path, columns=["timestamp"], filters=[("timestamp", ">=", CUTOFF)])["timestamp"]
            stamps = times.to_pylist()
            assert all(t >= CUTOFF for t in stamps)
            rows.append(dict(folder=folder, code=code, found=1, after=len(stamps),
                             first=min(stamps).isoformat() if stamps else "", last=max(stamps).isoformat() if stamps else ""))
    out = ROOT/"v314"
    out.mkdir(exist_ok=True, parents=True)
    with (out/"coverage.csv").open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for name in ("data", "raw"):
        group = [r for r in rows if r["folder"] == name]
        print(name, len(group), "found", sum(x["found"] for x in group), "later", sum(bool(x["after"]) for x in group),
              "last", max(r["last"] for r in group))


if __name__ == "__main__":
    scan()
