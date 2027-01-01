# -*- coding: utf-8 -*-
# python Stragety/Impulse/clock323.py  本机2026-08-07十点输入检查，见V323.md。无订单。
# 510300十日跌超4%优先，三日涨超2.5%其次。只比较两池前夜、提前11日与十点条件名单。
import csv
from hashlib import file_digest
from hashlib import sha256
from math import log
from math import prod
from statistics import median
from statistics import stdev
from zipfile import ZipFile

import numpy as np
import pandas as pd

import daily321 as daily
from gap320 import EVENT_HASH
from gap320 import SOURCE_ACTION
from gap320 import native
from historical_data import DEST
from historical_data import SOURCES
import main_data as data


TARGET = "2026-08-07"
ETF = "510300"
FUND = data.ROOT/"dot_jump_new_sample_20270101"/"hf_510300_20260820.parquet"
OUT = data.ROOT/"v323"


def archives():
    paths = {}
    for src in SOURCES+[DEST]:
        for code in pd.read_csv(src/"data/audit.csv", dtype={"code": str}).code.tolist()[1:]:
            paths[code] = src/"raw"/(code+".pq")
    paths[ETF] = FUND
    return paths


def check_fund(start):
    with FUND.open("rb") as stream:
        assert file_digest(stream, "sha256").hexdigest() == "a1503d8f91ef6f47524799b7126f30a7e3cbf3f2622cd813429cb7680eb112ec"
    assert sha256(SOURCE_ACTION.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == EVENT_HASH
    for path in [SOURCE_ACTION, data.ROOT/"v64/data/actions.csv"]:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            cash = [(r["date"], float(r["cash"]), float(r["split"])) for r in csv.DictReader(stream)
                    if r["code"] == ETF and "2026-01-01" <= r["date"] <= TARGET]
        assert cash == [("2026-01-19", .123, 1.)] and start > cash[-1][0]


def morning(frame, code):
    expected = pd.date_range(TARGET+" 09:30", periods=31, freq="min")
    assert frame.index.equals(expected), (code, "早盘缺分钟")
    assert frame.symbol.eq(code).all() and frame.exchange.eq(daily.symbol(code)[:2].upper()).all()
    bars = frame[data.FIELDS].to_numpy(dtype=float)
    assert np.isfinite(bars).all() and bars[:, 2].min() > 0 and bars[:, 4:].min() >= 0
    assert np.all(bars[:, 2] <= np.minimum(bars[:, 0], bars[:, 3]))
    assert np.all(bars[:, 1] >= np.maximum(bars[:, 0], bars[:, 3]))
    bars[:, :4] = bars[:, :4].round(3 if code == ETF else 2)
    return bars


def get_inputs():
    if not __debug__:
        raise RuntimeError("请开启断言")
    for file in [daily.DAY, daily.EVENT]:
        with file.open("rb") as stream:
            assert file_digest(stream, "sha256").hexdigest() in (
                "c1727393596f056acfae1614e4a32a64abf27346373372b78dc321c1f956ad0f",
                "fe4a712240ed6b430c9bb2d0299b6bf18a6575d0cde0dc8c830665c75a5efa98")
    members = daily.pools()
    codes = [ETF]+sorted(set().union(*members.values()))
    cash = daily.events(codes)
    paths = archives()
    history = {}
    quotes = {}
    audit = []
    with ZipFile(daily.DAY) as z:
        dates = [d for d in daily.official(z, ETF) if d < TARGET][-21:]
        check_fund(dates[0])
        index = pd.DatetimeIndex(dates).repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691, 781:901], 21), unit="m")
        for c in codes:
            folder = paths[c]
            df = pd.read_parquet(folder, filters=[("timestamp", ">=", pd.Timestamp(dates[0])),
                                                ("timestamp", "<=", pd.Timestamp(TARGET+" 10:00"))]).set_index("timestamp")
            full = data.check(df.iloc[:len(index)], c, index)
            partial = morning(df.iloc[len(index):], c)
            places = 3 if c == ETF else 2
            scale = 10**places
            closes = np.round(full[:, -1, 3], places).tolist()
            raw = daily.official(z, c)
            assert [round(v*scale) for v in closes] == [int(raw[d]["close"]) for d in dates], c
            total = full[:, :, 5].sum(axis=1)
            amount = np.array([float(raw[d]["amount"]) for d in dates])
            assert min(total) > 0 and min(amount) > 0 and min(full[:, :, 4].sum(axis=1)) > 0
            refs = [close-cash.get((c, d), 0.) for close, d in zip(closes, dates[1:]+[TARGET], strict=True)]
            assert min(refs) > 0
            history[c] = list(zip(closes[1:], refs[:-1], total[1:].tolist(), strict=True))
            quotes[c] = dict(close=float(partial[-1, 3]), volume=float(partial[-1, 4]), ref=refs[-1])
            day_pass = median(amount[1:]) >= 1e8
            minute_pass = median(total[1:]) >= 1e8
            assert day_pass == minute_pass, c
            audit.append(dict(code=c, path=folder.relative_to(data.ROOT).as_posix(),
                              first=dates[0], prior=len(index), morning=len(partial),
                              input_sha256=sha256(np.vstack([full.reshape(-1, 6), partial]).astype("<f8").tobytes()).hexdigest(),
                              close_matches=len(closes), max_amount_diff_pct=round(max(abs(total/amount-1))*100, 6),
                              above_floor=int(minute_pass), active=int(partial[-1, 4] > 0),
                              previous_change_pct=round((closes[-1]/refs[-2]-1)*100, 6),
                              ten_change_pct=round((quotes[c]["close"]/refs[-1]-1)*100, 6),
                              ex_prior=sum((c, d) in cash for d in dates[1:]), ex_today=cash.get((c, TARGET), 0.)))
    return members, history, quotes, dates[1:], audit


def eligible(rows, quote):
    move = quote["close"]/quote["ref"]
    assert abs(move-1) < .12 and all(abs(x[0]/x[1]-1) < .12 for x in rows)
    return (quote["volume"] > 0 and abs(move-1) < .093 and 3 < quote["close"] < 90
            and median(x[2] for x in rows) >= 1e8)


def ranking(codes, history, early):
    count = 10 if early else 20
    ratios = {c: [x[0]/x[1] for x in history[c][:count]] for c in codes}
    assert all(len(r) == count for r in ratios.values())
    return dict(dip=sorted(codes, key=lambda c: (-stdev(log(x) for x in ratios[c]), c)),
                jump=sorted(codes, key=lambda c: (-prod(ratios[c][:10]), c)))


def compare(members, history, quotes, dates):
    with (daily.HERE/"V321_picks.csv").open(encoding="utf8", newline="") as stream:
        previous = {r["mode"]: r for r in csv.DictReader(stream) if r["day"] == TARGET}
    simulator = native()
    assert set(simulator.STOCKS) == set(members["original"])
    x = simulator.new_day(None, TARGET.replace("-", ""), [d.replace("-", "") for d in dates], history, quotes, {})
    long_move = quotes[ETF]["close"]/history[ETF][-10][0]-1
    short_move = quotes[ETF]["close"]/history[ETF][-3][0]-1
    assert abs(long_move-x["long_move"]) < 1e-10 and abs(short_move-x["short_move"]) < 1e-10
    mode = "dip" if long_move < -.04 else "jump" if short_move > .025 else "cash"
    assert x["mode"] == mode
    for pool, names in members.items():
        before = [c for c in names if eligible(history[c], dict(close=history[c][-1][0], ref=history[c][-1][1], volume=1))]
        active = [c for c in names if eligible(history[c], quotes[c])]
        night = ranking(before, history, False)
        ten = ranking(active, history, False)
        early = ranking(names, {c: history[c][:10] for c in names}, True)
        union = set(early["dip"][:10]+early["jump"][:10])
        if pool == "original":
            assert x["eligible"] == len(active) and x["targets"] == ten.get(mode, [])[:5]
        for key in ten:
            first = night[key][:5]
            selected = ten[key][:5]
            assert first == previous[key][pool].split()
            assert len(before) == int(previous[key]["n_"+pool])
            yield dict(day=TARGET, pool=pool, conditional=key, signal=mode, etf=quotes[ETF]["close"],
                       etf_ref=quotes[ETF]["ref"], move10_pct=round(100*long_move, 6),
                       move3_pct=round(100*short_move, 6), n_prior=len(before), n_ten=len(active),
                       out_codes=" ".join(sorted(set(before)-set(active))),
                       in_codes=" ".join(sorted(set(active)-set(before))),
                       prior=" ".join(first), ten=" ".join(selected), seats=len(set(first)&set(selected)),
                       lead_date=dates[9], lead10=" ".join(early[key][:10]), union=len(union),
                       covered=len(union&set(selected)), missed=" ".join(c for c in selected if c not in union))


if __name__ == "__main__":
    result = get_inputs()
    rows = list(compare(*result[:4]))
    daily.save("audit", result[4], OUT)
    daily.save("compare", rows, OUT)
    print(pd.DataFrame(rows).drop(columns="lead10").to_string(index=False))
    print(pd.DataFrame(result[4])[["max_amount_diff_pct", "active", "ex_prior", "ex_today"]].describe())
