# -*- coding: utf-8 -*-
# python Stragety/Impulse/watch298.py。先执行check_close298.py。V298.md。离线生成并核验1月4日核价页。
# 两列按12月31日历史排，价格默认昨收、有量，非实收；不采集，不连接客户端，不交易。
import csv
from fractions import Fraction
from hashlib import sha256
import io
import json
from math import ceil, floor
from pathlib import Path
from unittest.mock import patch

import check_watch295 as checks
from main_data import ROOT
from price_interval293 import grid

HERE = Path(__file__).resolve().parent
OUT = ROOT/"v298"
TEMPLATE = "7081de52e2dbe16616b4b12e0f0852cb78e5d79c91e05c9a4b80c294eec6ef41"
PLAN = "03177cc6936718eba5792b0d401153d5c18fcd36a264ef2d19b0bb75af641266"
QUEUE = "7f8e9ff011a535befb9c014be0822850b987affa20fbaa367ec7477bfcefee33"


def frozen(path, fingerprint):
    content = path.read_bytes().replace(b"\r\n", b"\n")
    if sha256(content).hexdigest() != fingerprint:
        raise ValueError("source changed "+path.name)
    return content.decode("utf8")


def transform(page, plan, stocks):
    assert plan["asof"] == "2026-12-31" and plan["day"] == "2027-01-04"
    assert plan["orders_allowed"] is False and plan["hold_state"] == "unknown"
    assert plan["archive_passed"] and plan["morning_passed"]
    assert len(stocks) == len({s["code"] for s in stocks}) == 105
    values = []
    for row in stocks:
        code = row["code"]
        for side in checks.SIDES:
            assert plan[side][int(row[side])-1] == code
            assert plan[side+"_previous"][int(row[side+"_previous"])-1] == code
        values.append([code, row["original_name"], int(row["dip"]), int(row["jump"]),
                       grid(row["previous_close"], 100)])
    ref = grid(plan["previous_close"], 1000)
    down = ceil(ref*Fraction(plan["dip_ratio"]))-1
    up = floor(ref*Fraction(plan["jump_ratio"]))+1
    assert down == grid(plan["dip_max"], 1000) and up == grid(plan["jump_min"], 1000)
    assert (ref, down, up) == (4067, 3914, 4088)
    data = dict(stocks=values, ref=ref, down=down, up=up)
    start = page.index("const plan = ")+len("const plan = ")
    end = page.index(";\nfunction tick", start)
    page = page[:start]+"@@DATA@@"+page[end:]
    for old, new, count in [
            ("2026-12-31", plan["day"], 1), ("12 月 30 日", "2026 年 12 月 31 日", 1),
            ("<strong>2026 年 12 月 31 日</strong>", "<strong>2027 年 1 月 4 日</strong>", 1),
            ("V295　　使用 V278", "V298　　使用 12 月 31 日", 1),
            ("4.032", f"{ref/1000:.3f}", 4), ("3.906", f"{down/1000:.3f}", 2),
            ("3.907", f"{(down+1)/1000:.3f}", 1), ("4.071", f"{up/1000:.3f}", 2),
            ("示例二 · 第五名变化", "示例二 · 一席变化", 1)]:
        assert page.count(old) == count, old
        page = page.replace(old, new)
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return page.replace("@@DATA@@", payload), data


def verify(path, plan, stocks, data):
    baseline = [r["code"] for r in stocks if 3 < float(r["previous_close"]) < 90]
    assert len(baseline) >= 5
    previous = {r["code"]: grid(r["previous_close"], 100) for r in stocks}
    order = {s: plan[s] for s in checks.SIDES}
    cases = list(checks.trials(stocks))
    cases[0] = ["unchanged", "002456", previous["002456"], previous["002456"], True]
    fund = list(range(3500, 4701))
    with patch.object(checks, "PAGE", path):
        output = checks.evaluate(dict(trials=cases, archive=[], fund=fund))
    assert output["plan"] == data
    for row, bounds in zip(stocks, output["spans"], strict=True):
        if bounds[0] <= bounds[1]:
            assert bounds == [grid(row[k+"_if_unchanged"], 100) for k in ("min", "max")]
        else:
            assert not row["min_if_unchanged"] and not row["max_if_unchanged"]
    for v, obs in zip(fund, output["modes"], strict=True):
        ratio = Fraction(v, data["ref"])
        if abs(ratio-1) >= Fraction(12, 100):
            assert obs[0] == "invalid"
        else:
            down = ratio < Fraction(plan["dip_ratio"])
            up = ratio > Fraction(plan["jump_ratio"])
            assert obs[0] == ("dip" if down else "jump" if up else "cash")
            assert obs[1] == (3915-v if down else v-4087 if up else min(v-3914, 4088-v))
    rows = [checks.validate_one(order, previous, case, actual)
            for case, actual in zip(cases, output["runs"], strict=True)]
    assert all(rows)
    for side in checks.SIDES:
        assert rows[0][side+"_a"].split() == plan[side+"_previous"][:5]
        assert rows[0][side+"_a"].split() == [c for c in plan[side] if c in baseline][:5]
        print(side, rows[0][side+"_a"], output["runs"][0][side]["ties"])
    print("tests", len(fund), len(rows), "in range", len(baseline))


def run():
    if not __debug__:
        raise RuntimeError("requires assertions")
    template = frozen(HERE/"V295_watch.html", TEMPLATE)
    plan = json.loads(frozen(OUT/"plan.json", PLAN))
    stocks = list(csv.DictReader(io.StringIO(frozen(OUT/"queue.csv", QUEUE))))
    result = transform(template, plan, stocks)
    target = OUT/"watch.html"
    if target.exists() and target.read_bytes() != result[0].encode("utf8"):
        raise ValueError("different existing page")
    target.write_bytes(result[0].encode("utf8"))
    verify(target, plan, stocks, result[1])
    print(sha256(target.read_bytes()).hexdigest())


if __name__ == "__main__":
    run()
