# -*- coding: utf-8 -*-
# python Stragety/Impulse/gap320.py  用本机归档核对510300在2026-10-28的方向范围，见V320.md。
# 仅日线诊断。十日低于−4%优先，其次三日高于+2.5%。不推算十点成交，不交易。
import csv
from decimal import Decimal as D
from hashlib import sha256
import json
from types import ModuleType
from zipfile import ZipFile

import numpy as np

from bundle_round312 import DIGEST
from bundle_round312 import SOURCE
from inputs318 import COUNT
from inputs318 import INDEX
from inputs318 import PACK
from inputs318 import WIDTH
from inputs318 import checked
from inputs318 import require
from inputs318 import validate
from inputs318 import verify_index
from main_data import ROOT
from source_windows317 import MISSING
from source_windows317 import calendar


OUT = ROOT / "v320"
SOURCE_DAY = ROOT / "dot_etf_new_time_20270102" / "510300_tx.json"
SOURCE_ACTION = ROOT / "dot_etf_expansion_20270102" / "actions_parsed.csv"
DAY_HASH = "31f54b2d0a953406d6b8c5be5b66bd22683b4bcfbab26a04770601e82a382022"
EVENT_HASH = "c8c48efd90a8d841dc3de5c066bc1d3766c380203f858d103b0a3c3e05a083ce"


def aligned():
    with INDEX.open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    with ZipFile(PACK) as market:
        verify_index(market, rows)
        dates = checked(market, rows[0]).decode("ascii").splitlines()
        require(rows[1]["filename"] == "510300.f64", "基金错配")
        array = np.frombuffer(checked(market, rows[1]), dtype="<f8").reshape(COUNT, WIDTH)
        bars = validate("510300", array)
    return {day[:4]+"-"+day[4:6]+"-"+day[6:]: bars[i]
            for i, day in enumerate(dates) if "20240517" <= day <= "20260806"}


def relevant_days():
    sessions = calendar()
    pos = sessions.index(MISSING)
    return [d.isoformat() for d in sessions[pos-10:pos+1]]


def read_daily(days):
    txt = SOURCE_DAY.read_bytes()
    require(sha256(txt).hexdigest() == DAY_HASH, "日线归档变动")
    body = json.loads(txt[txt.index(b"{"):].rstrip(b"; \r\n"))
    all_days = body["data"]["sh510300"]["day"]
    records = {}
    for row in all_days:
        day = row[0]
        if "2024-05-17" <= day <= "2026-08-06" or day in days:
            require(day not in records, "日期重复")
            records[day] = row
    actions = SOURCE_ACTION.read_bytes().replace(b"\r\n", b"\n")
    require(sha256(actions).hexdigest() == EVENT_HASH, "权益归档变动")
    for item in csv.DictReader(actions.decode("utf-8-sig").splitlines()):
        if item["code"] == "510300":
            require(not days[0] < item["date"] <= days[-1], "窗口内有除权")
    require([d for d in records if d in days] == days and len(days) == 11, "窗口交易日不齐")
    return records


def crosscheck(days, records):
    paths = {
        "v94/raw": "05146c0a9eecbf3b478c33344abd074bf65efeb960c81a7c620c60124cccb494",
        "v125/2026-12-31/close": "dce117e8e2135d1fb9dc3a90aff965ee43336fb074fc30ed1efd5d7a340605ba",
    }
    fields = {"close": 2, "high": 3, "low": 4}
    rows = []
    for folder, digest in paths.items():
        blob = (ROOT / folder / "510300_cross.json").read_bytes()
        require(sha256(blob).hexdigest() == digest, "新浪日线归档变化")
        quotes = [r for r in json.loads(blob) if r["day"] in days]
        require([r["day"] for r in quotes] == days, "新浪日期不匹配")
        for name, column in fields.items():
            sample = quotes[:-1] if name == "close" else quotes[-1:]
            errors = [abs(D(str(row[name])) - D(records[row["day"]][column])) for row in sample]
            rows.append(dict(archive=folder, field=name, checked=len(errors), max_error=max(errors)))
    return rows


def compare(archive, daily):
    require(list(archive) == [d for d in daily if d <= "2026-08-06"] and len(archive) == 541,
            "重叠日期不一致")
    differences = {name: [] for name in ("open", "close", "high", "low")}
    outside = 0
    for day, bars in archive.items():
        raw = [D(x) for x in daily[day][1:5]]
        actual = [bars[0, 0], bars[-1, 3], max(bars[:, 1]), min(bars[:, 2])]
        require(0 < raw[3] <= min(raw[:2]) <= max(raw[:2]) <= raw[2], "日线异常")
        for k, key in enumerate(differences):
            differences[key].append(abs(raw[k]-D(str(actual[k]))))
        outside += int(not raw[3] <= D(str(bars[30, 3])) <= raw[2])
    return [dict(field=k, days=len(v), unequal=sum(x > 0 for x in v), max_error=max(v),
                 beyond_float=sum(x > D("1e-12") for x in v),
                 ten_outside=outside) for k, v in differences.items()]


def possible(lower, upper, dip, jump):
    require(0 < lower <= upper and min(dip, jump) > 0, "边界不合法")
    result = []
    if lower < dip:
        result.append("dip")
    if upper >= dip and lower <= jump and dip <= jump:
        result.append("flat")
    if upper >= dip and upper > jump:
        result.append("jump")
    require(result, "无方向")
    return result


def native():
    raw = SOURCE.read_text(encoding="utf8")
    require(sha256(raw.encode()).hexdigest() == DIGEST, "原模拟代码变化")
    q = ModuleType("check_only")
    exec(compile(raw, SOURCE.name, "exec"), q.__dict__)
    return q


def diagnose(prices, low, high, native_model):
    require(len(prices) == 10 and min(prices) > 0, "收盘不足")
    dip = prices[0]*D(".96")
    jump = prices[-3]*D("1.025")
    directions = possible(low, high, dip, jump)
    ratios = [float(after)/float(before) for before, after in zip(prices, prices[1:])]
    allowed = native_model.allowed_directions(ratios, 9, float(low), float(high), float(prices[-1]))
    expected = {0}
    if "dip" in directions:
        expected.add(11)
    if "jump" in directions:
        expected.add(2)
    require(expected <= allowed, "原程序未包含某个可能方向")
    return dict(day=MISSING.isoformat(), lower=low, upper=high, dip_below=dip, jump_above=jump,
                price_modes=" ".join(directions), clock=" ".join(map(str, sorted(allowed))),
                dip_gap=low-dip, jump_gap=jump-high)


def save(name, rows):
    with (OUT / (name + ".csv")).open("w", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run():
    require(__debug__, "请勿关闭断言")
    days = relevant_days()
    daily = read_daily(days)
    cross = crosscheck(days, daily)
    print(cross)
    require(all(row['max_error'] == 0 for row in cross), '腾讯与新浪日线不一致')
    coverage = compare(aligned(), daily)
    print(coverage)
    require(coverage[1]["beyond_float"] == 0, "收盘存在差异，停用简化")
    margins = {r["field"]: r["max_error"] for r in coverage}
    prices = [D(daily[day][2]) for day in days[:-1]]
    target = daily[days[-1]]
    low = D(target[4])
    high = D(target[3])
    model = native()
    results = [dict(case="raw", **diagnose(prices, low, high, model)),
               dict(case="wider", **diagnose(prices, low-margins["low"], high+margins["high"], model)),
               dict(case="extra_001", **diagnose(prices, low-D(".001"), high+D(".001"), model))]
    print(days, results)
    OUT.mkdir(parents=True, exist_ok=True)
    save("cross", cross)
    save("overlap", coverage)
    save("bounds", results)


if __name__ == "__main__":
    run()
