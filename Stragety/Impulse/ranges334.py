# -*- coding: utf-8 -*-
# python Stragety/Impulse/ranges334.py  V334.md。读本地五分钟原始行情与日线，判断十点方向范围。
# 只检查9月急涨与11月急跌的价格区间。不合成一分钟价格，不下单。
from collections import defaultdict
import csv
from hashlib import sha256
from io import StringIO
import json
from math import isfinite

from main_data import ROOT
from paired_pool307 import read
from reference331 import DIGEST, SOURCE, check_day, save


OUT = ROOT/"v334"
FIRST = "2026-09-22"
LAST = "2026-11-19"
ARCHIVES = {
    "etf_full": "aadc3fc4c55f72988eb8dddd5d5948e64d3f51eef7f6b93f03af642bf95a6288",
    "native_stock_gap": "0d98c4a062fa027837c4f89f55af797f33ca397778a0aeff81617b537f15e627"
}


def sha_file(path, checksum):
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == checksum, path
    return raw


def mapping(names):
    return {(("sh." if c.startswith(("5", "6")) else "sz.")+c).encode(): c for c in names}


def raw_five(wanted):
    output = defaultdict(dict)
    for tag, key in ARCHIVES.items():
        folder = ROOT/("dot_baostock_5m_"+tag+"_20270102")
        entries = json.loads(sha_file(folder/"manifest_partial.json", key))
        for item in entries:
            c = item["code"][3:]
            if c not in wanted or not any(item["start"] <= day <= item["end"] for day in wanted[c]):
                continue
            raw = sha_file(ROOT/item["path"], item["sha"])
            rows = list(csv.DictReader(StringIO(raw.decode("utf-8-sig"))))
            assert len(rows) == item["rows"]
            for r in rows:
                day = r["date"]
                if day not in wanted[c]:
                    continue
                assert day >= "2020-01-01" and r["code"].encode() in mapping([c]) and r["adjustflag"] == "3"
                assert r["time"][:8] == day.replace("-", "") and r["time"][12:] == "00000"
                t = int(r["time"][8:10])*60+int(r["time"][10:12])
                label = t-570 if t <= 690 else t-660
                bar = tuple(float(r[k]) for k in ("open", "high", "low", "close", "volume", "amount"))
                assert all(isfinite(x) and x >= 0 for x in bar)
                assert bar[2] > 0 and bar[2] <= min(bar[0], bar[3]) <= max(bar[0], bar[3]) <= bar[1]
                assert label not in output[day, c]
                output[day, c][label] = bar
    return output


def window(bars, side):
    assert side in (-1, 1)
    labels = range(45, 71, 5) if side == 1 else range(40, 111, 5)
    data = [bars[t] for t in labels if bars[t][4] > 0]
    assert data
    return min(r[2] for r in data), max(r[1] for r in data)


def load():
    assert __debug__
    pools = read("V328_pools.csv")
    tape = {r["day"]: r for r in read("V326_directions.csv")}
    days = list(tape)
    assert days == sorted(set(days)) and len(days) == 99
    manifest = json.loads(sha_file(SOURCE/"source_manifest.json", DIGEST))
    source = {r["date"]: r for r in manifest}
    targets = {}
    wanted = defaultdict(set)
    for day, length in ((FIRST, 3), (LAST, 12)):
        group = [r for r in pools if r["day"] == day]
        base = next(r for r in group if r["skip"] == "0")
        wide = next(r for r in group if r["skip"] == "1")
        candidates = wide["possible"].split()
        assert base["n"] == "1" and wide["n"] == "6" and len(candidates) == 6
        assert candidates[:5] == base["must"].split()
        i = days.index(day)
        period = days[i:i+length+1]
        assert len(period) == length+1
        targets[day] = (period, candidates)
        for c in candidates+["510300"]:
            wanted[c].update(period)
    five = raw_five(wanted)
    checks = []
    signals = []
    prior = {}
    for day in days:
        names = sorted(c for c in wanted if c != "510300" and day in wanted[c])
        if not names:
            continue
        item = source[day]
        actual = check_day(day, (ROOT/item["path"]).read_bytes(), item["sha256"], mapping(names))
        for c in names+["510300"]:
            bars = five[day, c]
            assert sorted(bars) == list(range(5, 241, 5)), (day, c)
            if c == "510300":
                close = int(tape[day]["close"])/1000
                unit = .001
            else:
                traded, close, ref = actual[c]
                assert traded, (day, c, "suspension")
                if day not in targets:
                    assert abs(prior[c]-ref) < .00001, (day, c, "corporate event")
                prior[c] = close
                unit = .01
            err = bars[240][3]-close
            assert abs(err) <= unit+.000001, (day, c, err)
            bad = [t for t, b in bars.items() if b[4] and not b[2]-unit-.000001 <= b[5]/b[4] <= b[1]+unit+.000001]
            checks.append(dict(day=day, code=c, close_error=round(err, 5), no_volume=sum(not b[4] for b in bars.values()),
                               vwap_outside=" ".join(map(str, bad))))
        if day in targets:
            q = five[day, "510300"][30]
            assert q[4] > 0
            ref = int(tape[day]["short_ref" if day == FIRST else "long_ref"])/1000
            boundary = ref*(1.025 if day == FIRST else .96)
            signals.append(dict(day=day, low=q[2], high=q[1], close=q[3], boundary=round(boundary, 6),
                                entire=int(q[2] > boundary if day == FIRST else q[1] < boundary),
                                move_lo=round(100*(q[2]/ref-1), 6), move_hi=round(100*(q[1]/ref-1), 6)))
    assert len(checks) == 119
    save("sources", checks, OUT)
    save("signals", signals, OUT)
    return targets, five


if __name__ == "__main__":
    load()
