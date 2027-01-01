# -*- coding: utf-8 -*-
# python Stragety/Impulse/summary303.py。见V303.md。对比两种独立解释器的算术结果。
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]/"output"/"impulse"
HERE = ROOT/"v303"
VERSIONS = ("3.12.14", "3.6.8")


def read(folder, version):
    value = json.loads((folder/("cent_"+version+".json")).read_bytes())
    assert value["runtime"] == version and value["total"] == 11410
    assert len(value["synthetic"]) == 96
    return value


def save(name, rows):
    with (HERE/(name+".csv")).open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    with (HERE/"cases.csv").open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1680
    summary = []
    for side in ("dip", "jump"):
        for category in ("signal", "idle", "other", "all"):
            data = [r for r in rows if r["side"] == side and (category == "all" or r["category"] == category)]
            good = [r for r in data if not r["thin"] and not r["invalid"]]
            item = dict(side=side, category=category, cases=len(data), checked=len(good),
                        thin=sum(bool(r["thin"]) for r in data), invalid=sum(bool(r["invalid"]) for r in data))
            assert item["invalid"]+item["thin"]+item["checked"] == len(data)
            for capital in ("cash10000", "cash30000", "cash50000", "cash100000"):
                item[capital] = sum(r[capital] == "5" for r in good)
            summary.append(item)
    save("summary", summary)
    records = []
    for version in VERSIONS:
        source = read(HERE, version)
        assert all(x["at"] for x in source["synthetic"])
        for r in source["mismatch"]:
            assert r["offset"] == 1 and float(r["total"]) > float(r["available"])
            records.append(dict(runtime=version, **dict(r, missing=" ".join(r["missing"]))))
    save("mismatch", records)
    print(summary[3], summary[-1], "exceptions", len(records))


if __name__ == "__main__":
    run()
