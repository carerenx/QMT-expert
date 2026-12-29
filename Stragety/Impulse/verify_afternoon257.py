"""python Stragety/Impulse/verify_afternoon257.py. Independent audit of V257. No network."""
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
import math
from fractions import Fraction

import pandas as pd

from afternoon257 import OUT, audit, symbols
from observation_core import require

HASHES = {
    35: "9c1f62d154ded167ddae1b005cd9bed384c44ceed4f9a44c1ac243c3c3637e28",
    36: "817feb23f8c428bc6d684831081e8992e60857177774793fcb4d5d2d50b5ccf7",
    37: "07d3af6b885c4f20d31077f50a26718e406d7bb5fd65dd506d52f80893b93df6",
}


def reconstruct(c, n):
    body = json.loads((OUT/str(n)/(c+".json")).read_bytes())
    symbol = ("sh" if c.startswith(("5", "6")) else "sz") + c
    sessions = [x for x in body["data"][symbol]["data"] if x["date"] == "20261229"]
    require(len(sessions) == 1, "wrong date")
    session = sessions[0]
    ticks = [line.split() for line in session["data"] if line.startswith("13")]
    values = {int(r[0]): r for r in ticks}
    require(len(values) == len(ticks), "repeated time")
    ref = Fraction(session["prec"])
    points = {}
    for label in range(1334, min(1300+n, 1336)+1):
        current = values[label]
        prev = values[label-1]
        price = Fraction(current[1])
        lots = int(current[2]) - int(prev[2])
        amount = Decimal(current[3]) - Decimal(prev[3])
        require(ref > 0 and price > 0 and lots >= 0 and amount >= 0, "bad minute")
        price_fields = dict(close=price, volume=100*lots, amount=amount)
        if c != "510300":
            price_fields.update(capacity=(lots//100)*100, buy=math.floor(min(price*101, ref*Fraction(219, 2))),
                                sell=math.ceil(max(price*99, ref*Fraction(181, 2))))
        points[label] = price_fields
    return points, int(1300+n+1 in values)


def run():
    evidence = audit()
    names = symbols()
    inputs = {}
    markers = {}
    for n, expected in HASHES.items():
        require(sha256((OUT/str(n)/"requests.json").read_bytes()).hexdigest() == expected, "changed capture")
        for code in names:
            snapshot = reconstruct(code, n)
            markers[n+1300, code] = snapshot[1]
            for label, values in snapshot[0].items():
                inputs[n+1300, code, label] = values
    counts = Counter()
    for name in ("detail", "fund"):
        data = pd.read_csv(OUT/(name+".csv"), dtype={"code": str})
        require(len(data) == (95 if name == "detail" else 5) and not data.duplicated(
            ["label", "earlier", "later", "code"]).any(), "bad comparison count")
        for row in data.itertuples():
            a = inputs[row.earlier, row.code, row.label]
            b = inputs[row.later, row.code, row.label]
            for key in a:
                require(getattr(row, key) == int(a[key] != b[key]), "independent mismatch")
            if name == "detail" and row.label == row.earlier:
                counts[row.label, markers[row.label, row.code], a != b] += 1
    require(audit() == evidence, "changed data while checking")
    report = []
    for label in (1335, 1336):
        for flag in (0, 1):
            changed = counts[label, flag, True]
            total = counts[label, flag, False] + changed
            report.append(dict(label=label, next_label_seen=flag, stocks=total, changed=changed))
    frame = pd.DataFrame(report)
    require(frame.stocks.sum() == 38, "wrong population")
    frame.to_csv(OUT/"labels.csv", index=False)
    print(frame.to_string(index=False))


if __name__ == "__main__":
    run()
