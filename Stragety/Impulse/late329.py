# -*- coding: utf-8 -*-
# python Stragety/Impulse/late329.py  离线核验同花顺原始一分钟、BaoStock日线与通达信。资料见V329.md。
# 仅原105及510300，逐日核验241个时标，停牌和缺失不得成交。无联网与交易入口。
import csv
from hashlib import file_digest
from hashlib import sha256
from io import StringIO
import json
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np
import pandas as pd

import daily321 as d
from gap320 import native
from inputs318 import universe
from pulse326 import history


OUT = d.ROOT/"v329"
MINUTES = d.ROOT/"dot_ths_native_late_minute_20270102"
DAILY = d.ROOT/"dot_ths_late_daily_reference_20270102"
GRID = np.r_[570:691, 781:901]


def manifest(folder, digest):
    blob = (folder/"source_manifest.json").read_bytes()
    assert sha256(blob).hexdigest() == digest
    return json.loads(blob)


def validated(folder, name, record):
    blob = (folder/"raw"/name).read_bytes()
    assert sha256(blob).hexdigest() == record["sha256"] and len(blob) == record["bytes"]
    return blob


def minute_file(code, entry):
    content = json.loads(validated(MINUTES, code+".json", entry))
    assert content["status_code"] == 0 and len(content["data"]["quote_data"]) == 1
    packet = content["data"]["quote_data"][0]
    expected = "20" if code == "510300" else "17" if code[0] == "6" else "33"
    assert packet["code"] == entry["code"] == code and packet["market"] == entry["market"] == expected
    assert packet["data_fields"] == ["1", "7", "8", "9", "11", "13", "19"]
    values = np.array(packet["value"], dtype=float)
    assert values.shape == (entry["rows"], 7) and len(values) == 241*entry["days"]
    assert np.isfinite(values).all() and (values[:, 3] > 0).all() and (values[:, 5:] >= 0).all()
    assert np.all(values[:, 2] >= np.maximum(values[:, 1], values[:, 4]))
    assert np.all(values[:, 3] <= np.minimum(values[:, 1], values[:, 4]))
    time = pd.to_datetime(values[:, 0].astype(np.int64), unit="ms", utc=True).tz_convert("Asia/Shanghai").tz_localize(None)
    days = time[::241].normalize()
    assert days[0] >= pd.Timestamp("2026-10-16") and days[-1] <= pd.Timestamp("2026-12-31")
    assert days.is_unique and days.is_monotonic_increasing
    labels = days.repeat(241)+pd.to_timedelta(np.tile(GRID, len(days)), unit="m")
    assert time.equals(labels) and str(time[0]) == entry["first"] and str(time[-1]) == entry["last"]
    return dict(zip(days.strftime("%Y-%m-%d"), values[:, 1:].reshape(-1, 241, 6), strict=True))


def match(m, i, j, bars):
    assert m.trade[i, j] and bars.shape == (241, 6)
    actual = [bars[0, 0], max(bars[:, 1]), min(bars[:, 2]), bars[-1, 3]]
    assert np.allclose(actual, m.ohlc[i, j], atol=1e-6, rtol=0), (i, j, actual, m.ohlc[i, j])
    change_v = abs(bars[:, 4].sum()/m.volume[i, j]-1)
    change_a = abs(bars[:, 5].sum()/m.amount.iat[i, j]-1)
    assert max(change_a, change_v) <= .01, (i, j, change_v, change_a)
    idx = bars[:, 4] > 0
    vwap = bars[idx, 5]/bars[idx, 4]
    invalid = (vwap < bars[idx, 2]-.011) | (vwap > bars[idx, 1]+.011)
    return change_v, change_a, int(sum(invalid))


def reference_cash(code, day, cash):
    # 龙佰集团公告2026-079。回购股份不参与，除息折算与持股派现分开。
    if (code, day) == ("002601", "2026-11-27"):
        assert cash == .30
        return .2917475
    # 美的集团公告2026-088。
    if (code, day) == ("000333", "2026-11-30"):
        assert cash == .50
        return .4847312
    return cash


def daily_rows(m, cal, official, dates, entries):
    event_check = []
    with d.EVENT.open("rb") as f:
        assert file_digest(f, "sha256").hexdigest() == "fe4a712240ed6b430c9bb2d0299b6bf18a6575d0cde0dc8c830665c75a5efa98"
    actions = d.events(m.codes)
    last = {c: int(official[c][cal[cal.index(dates[0])-1]]["close"])/(1000 if j == 0 else 100)
            for j, c in enumerate(m.codes)}
    for i, day in enumerate(dates):
        text = validated(DAILY, day+".csv", entries[i]).decode("utf-8-sig")
        provider = list(csv.DictReader(StringIO(text)))
        rows = {r["code"]: r for r in provider}
        assert len(rows) == len(provider) == entries[i]["rows"]
        for j, c in enumerate(m.codes):
            one = official[c].get(day)
            cash = actions.get((c, day), 0.)
            assert (one is None) == (c == "002129" and "2026-11-02" <= day <= "2026-11-13")
            if one is not None:
                values = [int(one[k])/(1000 if j == 0 else 100) for k in ("open", "high", "low", "close")]
                m.ohlc[i, j] = values
                m.trade[i, j] = True
                m.volume[i, j] = int(one["volume"])
                m.amount.iat[i, j] = float(one["amount"])
                implied = m.amount.iat[i, j]/m.volume[i, j]
                units = [u for u in (1, 100) if values[2]*.98 <= implied/u <= values[1]*1.02]
                assert len(units) == 1
                m.units[i, j] = units[0]
                m.volume[i, j] *= units[0]
                m.close[i, j] = values[-1]
            else:
                m.close[i, j] = last[c]
            if j:
                record = rows[("sh." if c[0] == "6" else "sz.")+c]
                assert record["date"] == day and record["adjustflag"] == "3" and record["isST"] == "0"
                assert record["tradestatus"] == ("1" if one is not None else "0")
                assert float(record["close"]) == m.close[i, j]
                if one is not None:
                    assert [float(record[k]) for k in ("open", "high", "low", "close")] == values
                    assert abs(float(record["amount"])/m.amount.iat[i, j]-1) < .01
                    assert abs(float(record["volume"])/m.volume[i, j]-1) < .01
                    m.amount.iat[i, j] = float(record["amount"])
                    m.volume[i, j] = float(record["volume"])
                else:
                    assert float(record["volume"] or 0) == float(record["amount"] or 0) == 0
                ref = float(record["preclose"])
            else:
                ref = last[c]
                assert cash == 0
            adjustment = reference_cash(c, day, cash)
            if cash or ref != last[c]:
                event_check.append(dict(day=day, code=c, previous=last[c], reference=ref,
                                        gross=round(cash, 7), adjustment=round(adjustment, 7), residual=round(ref-last[c]+adjustment, 7)))
            assert abs(last[c]-adjustment-ref) <= .0051, (day, c, last[c], cash, ref)
            m.reference[i, j] = ref
            m.div[i, j] = cash*.8
            last[c] = m.close[i, j]
    assert (abs(m.close/m.reference-1) < .12).all()
    return event_check


def load():
    if not __debug__:
        raise RuntimeError("需要数据断言")
    cal = list(history())
    codes = universe()
    assert codes == list(native().CODES)
    minutes = manifest(MINUTES, "eb9a298468a750aa21c9615e24e30d22f534b1ac1515a3f5953e7f00a250b90f")
    entries = manifest(DAILY, "e5831f73751ecac5a7bb0a0027e9cde3f9e75fb7f075c779167301b67132b25f")
    dates = [r["date"] for r in entries]
    assert dates == cal[-55:]
    lookup = {r["code"]: r for r in minutes}
    assert len(lookup) == len(minutes)
    shape = (len(dates), len(codes))
    m = SimpleNamespace(codes=codes, days=pd.DatetimeIndex(dates), ohlc=np.full((*shape, 4), np.nan),
                        trade=np.zeros(shape, bool), close=np.zeros(shape), reference=np.zeros(shape),
                        units=np.zeros(shape), volume=np.zeros(shape), amount=pd.DataFrame(np.zeros(shape)),
                        bars=np.full((len(dates), 241, len(codes), 6), np.nan),
                        div=np.zeros(shape), split=np.ones(shape), sell_tax=np.full(len(dates), .0005),
                        available=np.zeros(shape, bool), pool="original")
    with ZipFile(d.DAY) as z:
        official = {code: d.official(z, code) for code in codes}
    events = daily_rows(m, cal, official, dates, entries)
    checks = []
    for j, code in enumerate(codes):
        entry = lookup[code]
        parsed = minute_file(code, entry)
        assert set(parsed) <= set(dates)
        residual = []
        for day, data in parsed.items():
            i = dates.index(day)
            residual.append(match(m, i, j, data))
            m.available[i, j] = True
            m.bars[i, :, j] = data
        checks.append(dict(code=code, first=min(parsed), last=max(parsed), days=len(parsed),
                           volume_max_bp=round(max(r[0] for r in residual)*10000, 6),
                           amount_max_bp=round(max(r[1] for r in residual)*10000, 6),
                           lots=int(sum(m.units[:, j] == 100)), avg_outside=sum(r[2] for r in residual), sha256=entry["sha256"]))
    summary = [dict(day=day, actual=sum(m.available[i]), traded=sum(m.trade[i]),
                    missing=" ".join(c for j, c in enumerate(codes) if m.trade[i, j] and not m.available[i, j]),
                    halted=" ".join(c for j, c in enumerate(codes) if not m.trade[i, j]))
               for i, day in enumerate(dates)]
    m.start = next(i for i in range(20, len(dates)) if m.available[i:].all())
    assert m.start >= 20 and dates[m.start] == "2026-11-16" and m.available[m.start-11:, 0].all()
    assert m.available[dates.index("2026-10-28"), 0] and np.isfinite(m.bars[m.start:]).all()
    return m, checks, summary, events


if __name__ == "__main__":
    result = load()
    for name, entries in zip(["inputs", "dates", "events"], result[1:], strict=True):
        d.save(name, entries, OUT)
    print("verified", len(result[1]), result[0].available.sum(), "complete", len(result[2])-result[0].start)
