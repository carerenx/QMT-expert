# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_reads258.py. Offline V257 evidence only. See V258.md."""
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

from afternoon257 import DAY, OUT, audit, symbols
from check_afternoon257 import FIELDS, PAIRS, afternoon, aggregate
from check_qmt253 import strategy
from counter_quote_core import select
from observation_core import require
from verify_afternoon257 import HASHES, reconstruct


def run():
    q = strategy()
    evidence = audit()
    codes = symbols()
    records = {}
    expected = {}
    for minute, digest in HASHES.items():
        folder = OUT / str(minute)
        require(sha256((folder / "requests.json").read_bytes()).hexdigest() == digest, "wrong batch")
        for code in codes:
            raw = (folder / (code + ".json")).read_bytes()
            rec = select(json.loads(raw), code, DAY)
            points = reconstruct(code, minute)[0]
            for label, values in points.items():
                row = afternoon(rec, label - 1300, code, q)
                key = (minute, label - 1300, code)
                records[key] = {k: float(row[k]) for k in ("ref", "close", "volume", "amount")}
                expected[key] = values

    frames = {}
    for name in ("detail", "fund"):
        table = pd.read_csv(OUT / (name + ".csv"), dtype={"code": str})
        frames[name] = table.set_index(["label", "earlier", "later", "code"])
        require(frames[name].index.is_unique, "duplicate pair")
    require(len(frames["detail"]) == 95 and len(frames["fund"]) == 5, "bad sample")
    summary = aggregate(frames["detail"].reset_index())
    pd.testing.assert_frame_equal(summary, pd.read_csv(Path(__file__).with_name("V257_summary.csv")),
                                  check_dtype=False, check_exact=True)
    count = 0
    for label, a, b in PAIRS:
        first = {c: records[a, label, c] for c in codes}
        second = {c: records[b, label, c] for c in codes}
        changes = q.compare_reads(first, second)
        for code in codes:
            old = expected[a, label, code]
            new = expected[b, label, code]
            flags = [k for k in FIELDS if k in old and old[k] != new[k]]
            frame = frames["fund" if code == q.ETF else "detail"]
            row = frame.loc[(1300+label, 1300+a, 1300+b, code)]
            require(flags == [k for k in FIELDS if k in old and row[k] == 1], "V257 mismatch")
            require(changes.get(code, []) == flags, "observation mismatch " + code)
            count += 1
        print(1300+label, 1300+a, 1300+b, "stocks", len(set(changes)-{q.ETF}), "ETF", changes.get(q.ETF, []))
    require(count == 100 and audit() == evidence, "missing or changed sample")
    print("100 comparisons passed. Public afternoon quotes only.")


if __name__ == "__main__":
    run()
