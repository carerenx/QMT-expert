# -*- coding: utf-8 -*-
# python -I -B -S Stragety/Impulse/smoke_first303.py original。见V303.md。仅运行封存的空仓算例。
from hashlib import sha256
import json
import math
import os
import sys
from types import ModuleType

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "output", "impulse")
SOURCE = os.path.join(os.path.dirname(HERE), "MyPy-Q", "QMT_宽基脉冲_v302_逐日计时模拟.py")
INPUT = "7d0de82cae0c5441927dce4389ad74f35165f232fbaf57ff3577663ff9341c39"
ORIGINAL = "3009f2665431c0551dec692c94877961a82a77794c43bde2c1ec59fe285a09cb"


def load(label):
    artifact = os.path.join(ROOT, "v303", "prior302.txt")
    path = artifact if label == "original" and os.path.isfile(artifact) else SOURCE
    with open(path, "rb") as f:
        raw = f.read().replace(b"\r\n", b"\n")
    expected = ORIGINAL if label == "original" else "85ad706f04f34b00c04811b5d57e1961d14b0301d3b6e57c8fe3bcb5bcb8dc2f"
    if sha256(raw).hexdigest() != expected:
        raise ValueError("different script, first run check_first303.py")
    q = ModuleType("paper")
    exec(compile(raw, SOURCE, "exec"), q.__dict__)
    assert q.MODE == "PAPER" and q.NAME == "Impulse302"
    return q, sha256(raw).hexdigest()


def run(q, side, day, data, cents):
    state = dict(day=day.replace("-", ""), mode=side, targets=list(data), opening={}, positions={},
                 last=39, halt="", budget=None, exhausted=[], orders={}, refill=False,
                 exposure=.5 if side == "dip" else 1., refs={c: v["ref"] for c, v in data.items()})
    orders = q.propose(state, 41, data, cents/100., {})
    actual = dict.fromkeys(data, 0)
    for o in orders:
        actual[o["code"]] = o["qty"]
    return actual


def synthetic(q):
    # One lot at limit p cents costs p yuan plus model charges. Model amounts below 12000 use minimum commission.
    answer = []
    for p in range(1, 12001):
        scaled = 4*(p*100152+500000)
        if scaled % 1000:
            continue
        cents = scaled//1000
        names = q.STOCKS[:5]
        data = {}
        for j, code in enumerate(names):
            price = (p if j == 0 else max(1, p//4))/101.
            data[code] = dict(ref=price, close=price, volume=10000)
        assert round(100*q.limit_price(data[names[0]], 1)) == p
        hits = [all(run(q, "jump", "20260105", data, cents+k).values()) for k in (-1, 0, 1)]
        assert not hits[0] and hits[2]
        answer.append(dict(limit=p, equity=cents, at=int(hits[1])))
    return answer


def trial(label):
    if not __debug__ or label not in ("original", "revised"):
        raise ValueError("need original or revised")
    q, code_hash = load(label)
    assert (label == "original") == (code_hash == ORIGINAL)
    with open(os.path.join(ROOT, "v303", "first.json"), "rb") as f:
        raw = f.read()
    assert sha256(raw).hexdigest() == INPUT
    groups = json.loads(raw.decode("utf8"))
    assert len(groups) == 1630
    mismatch = []
    total = 0
    for row in groups:
        data = row["data"]
        assert len(row["limits"]) == len(row["expected"]) == 7
        for n, amount in enumerate(row["limits"]):
            sizes = run(q, row["side"], row["day"], data, amount)
            total += 1
            if sizes != row["expected"][n]:
                floors = [math.ceil(q.reserve(q.limit_price(data[c], 1)*100)*102+1e-6)/100 for c in sorted(data)]
                available = amount/(200. if row["side"] == "dip" else 100.)
                mismatch.append(dict(day=row["day"], side=row["side"], category=row["category"], offset=n,
                                     cents=amount, count=sum(int(v>0) for v in sizes.values()),
                                     total=repr(sum(floors)), available=repr(available),
                                     missing=sorted(c for c in sizes if not sizes[c])))
    runtime = sys.version.split()[0]
    result = dict(digest=code_hash, runtime=runtime, total=total, mismatch=mismatch, synthetic=synthetic(q))
    directory = os.path.join(ROOT, "v303" if label == "original" else "v304")
    path = os.path.join(directory, "cent_"+runtime+".json")
    raw = json.dumps(result, sort_keys=True, allow_nan=False).encode("ascii")
    if os.path.isfile(path):
        with open(path, "rb") as f:
            assert f.read() == raw
    else:
        with open(path, "xb") as f:
            f.write(raw)
    if sys.stdout:
        print(runtime, "tested", total, "disagree", len(mismatch),
              "cap equality failures", sum(1-r["at"] for r in result["synthetic"]))


if __name__ == "__main__":
    trial(sys.argv[1])
