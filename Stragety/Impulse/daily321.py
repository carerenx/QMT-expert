# -*- coding: utf-8 -*-
# python Stragety/Impulse/daily321.py  仅核验本机归档，不联网。口径与复现见V321.md。
# 重算2020合成105，按2026年官方日线、历史权息与腾讯日线交叉检查两池。
from collections import Counter
import csv
from datetime import date
from hashlib import file_digest
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from main_data import ROOT
from selection_core import score_2020


HERE = Path(__file__).resolve().parent
TDX = ROOT / "dot_tdx_daily_20270102"
OUT = ROOT / "v321"
DAY = TDX / "hsjday.zip"
EVENT = ROOT / "dot_tdx_gbbq_20270102" / "gbbq_latest.parquet"
FLAG = TDX / "adjustment_disagreement_local.json"
FIRST = "2026-08-07"
END = "2026-12-31"
DAY_FIELDS = np.dtype([("date", "<u4"), ("open", "<u4"), ("high", "<u4"),
                       ("low", "<u4"), ("close", "<u4"), ("amount", "<f4"),
                       ("volume", "<u4"), ("reserved", "<u4")])


def save(name, rows, folder=OUT):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / (name + ".csv")).open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def column(name, key):
    with (HERE / name).open(encoding="utf-8-sig") as f:
        return [r[key] for r in csv.DictReader(f)]


def pools():
    original = sorted(column("original105.csv", "code"))
    combined = column("V210_pools.csv", "combined")
    rebuilt = score_2020()
    assert len(rebuilt) == 271 and list(rebuilt.index[:105]) == combined
    combined = sorted(combined)
    assert len(set(combined) & set(original)) == 68
    for codes, digest in [
        (original, "4c05075ac19f727ee34efebcf188b0dd0a3b1492aa2686728d2d0d8e479faa70"),
        (combined, "8d76b2f05f553d81be005ded0055dc472c54faa1aeb68cbd3b0389ff8cb0897f")
    ]:
        assert len(set(codes)) == len(codes) == 105 and sha256(" ".join(codes).encode()).hexdigest() == digest
    return dict(original=original, combined=combined)


def symbol(code):
    return ("sh" if code[0] in "56" else "sz") + code


def official(archive, code):
    ticker = symbol(code)
    path = ticker[:2] + "/lday/" + ticker + ".day"
    blob = archive.read(path)
    assert len(blob) % 32 == 0 and archive.namelist().count(path) == 1
    raw = np.frombuffer(blob, dtype=DAY_FIELDS)
    selected = raw[(raw["date"] >= 20260101) & (raw["date"] <= 20261231)]
    dates = [date.fromisoformat(str(t)).isoformat() for t in selected["date"]]
    assert dates == sorted(set(dates))
    return dict(zip(dates, selected, strict=True))


def tencent(code, original):
    folders = ["v94/raw", "v125/2026-12-31/close"] if code in original else []
    result = {}
    hashes = []
    for folder in folders + (["v321/tx"] if not folders or code == "002601" else []):
        suffix = "_daily.json" if folder in folders else ".json"
        path = ROOT / folder / (code + suffix)
        blob = path.read_bytes()
        data = json.loads(blob)
        parsed = folder not in folders
        if parsed:
            assert data["ticker"] == code and symbol(code) in data["source"]
        rows = data["rows"] if parsed else data["data"][symbol(code)]["day"]
        assert [v[0] for v in rows] == sorted({r[0] for r in rows})
        for row in rows:
            if not FIRST <= row[0] <= END:
                continue
            quote = tuple(float(v) for v in row[1:5])
            assert result.setdefault(row[0], quote) == quote, (code, row[0], "腾讯存档变动")
        hashes.append(dict(code=code, folder=folder, sha256=sha256(blob).hexdigest(),
                           obtained=data["date"][:10] if parsed else
                           ("2026-12-21" if folder == "v94/raw" else "2026-12-31")))
    return result, hashes


def events(codes):
    frame = pd.read_parquet(EVENT, filters=[("datetime", ">=", 20260101), ("datetime", "<=", 20261231),
                                            ("category", "=", 1), ("code", "in", codes)])
    result = {}
    for r in frame.itertuples():
        if r.market not in (0, 1) or (r.market == 1) != symbol(r.code).startswith("sh"):
            continue
        key = (r.code, date.fromisoformat(str(r.datetime)).isoformat())
        # The two frozen lists only have cash events here. Do not infer stock or rights dates.
        assert key not in result and r.songgu_qianzongguben == r.peigu_houzongguben == 0
        assert np.isfinite(r.hongli_panqianliutong) and r.hongli_panqianliutong >= 0
        result[key] = float(r.hongli_panqianliutong)/10
    return result


def source_inputs():
    if not __debug__:
        raise RuntimeError("请勿关闭断言")
    for path, digest in (
        (DAY, "c1727393596f056acfae1614e4a32a64abf27346373372b78dc321c1f956ad0f"),
        (EVENT, "fe4a712240ed6b430c9bb2d0299b6bf18a6575d0cde0dc8c830665c75a5efa98"),
        (FLAG, "cf657a03b2900a3f40273e6866e25912b002456dd8408a3a1e1f5cb26ee82342")
    ):
        with path.open("rb") as stream:
            assert file_digest(stream, "sha256").hexdigest() == digest, path
    members = pools()
    codes = sorted(set(members["original"]) | set(members["combined"]))
    blocked = {s[-6:] for s in json.loads(FLAG.read_bytes())} & set(codes)
    assert blocked == {"600763"}
    dividends = events(codes)
    book = {}
    checks = []
    sources = []
    with ZipFile(DAY) as z:
        cal = list(official(z, "510300"))
        test = [d for d in cal if FIRST <= d <= END]
        assert len(cal) == 242 and len(test) == 99 and test[0] == FIRST and test[-1] == END
        for code in codes:
            raw = official(z, code)
            tx = tencent(code, members["original"])
            sources.extend(tx[1])
            counter = Counter()
            assert set(raw) <= set(cal)
            missing = sorted(set(test) - set(raw))
            last = None
            accrued = 0.
            rows = {}
            for day in cal:
                accrued += dividends.get((code, day), 0.)
                if day not in raw:
                    continue
                row = raw[day]
                prices = tuple(int(row[k])/100 for k in ("open", "close", "high", "low"))
                assert 0 < prices[3] <= min(prices[:2]) <= max(prices[:2]) <= prices[2]
                amount = float(row["amount"])
                volume = int(row["volume"])
                assert np.isfinite(amount) and amount > 0 and volume > 0
                vwap = amount/volume
                unit = next((u for u in (1, 100) if prices[3]*.98 <= vwap/u <= prices[2]*1.02), None)
                assert unit, (day, code, "量额单位")
                counter["lots"] += int(unit == 100)
                if day >= FIRST:
                    if day in tx[0]:
                        counter["matched"] += int(prices == tx[0][day])
                        counter["paired"] += 1
                    counter["events"] += int(accrued > 0)
                ref = last-accrued if last is not None else None
                if ref is not None:
                    assert ref > 0 and abs(prices[1]/ref-1) < .12, (code, day, "日参考")
                rows[day] = dict(open=prices[0], close=prices[1], ref=ref, amount=amount,
                                 dividend=accrued, volume=volume*unit)
                last = prices[1]
                accrued = 0.
            checks.append(dict(code=code, original=int(code in members["original"]),
                               combined=int(code in members["combined"]), sessions=len(raw),
                               evaluated=len(test)-len(missing), absent=" ".join(missing),
                               paired=counter["paired"], exact=counter["matched"],
                               provider_only=len(set(tx[0])-set(raw)), cash_events=counter["events"],
                               unit100=counter["lots"], flag_from="2026-12-10" if code in blocked else ""))
            book[code] = rows
    assert set(d for _, d in dividends) <= set(cal)
    return dict(calendar=cal, book=book, members=members, blocked=blocked, checks=checks, sources=sources)


def verify(data):
    for row in data["checks"]:
        assert row["paired"] == row["exact"] == row["evaluated"] and not row["provider_only"], row


if __name__ == "__main__":
    inputs = source_inputs()
    save("coverage", inputs["checks"])
    save("sources", inputs["sources"])
    print({k: sum(r[k] for r in inputs["checks"]) for k in ("paired", "exact", "evaluated", "cash_events")})
    verify(inputs)
