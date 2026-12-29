# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_depth273.py. Offline archived book comparison. See V273.md."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pandas as pd

import check_qmt253 as native
import review271
from check_pairs272 import PAIRS, batch, coverage
from check_public270 import FULL, manifest
from main_data import ROOT
from observation_core import require
from public_book_core import decode, read_one


OUT = ROOT/"v273"
PIN = "379c1e5e5e4480baacdbe09cf443a67fa2111720"
DIGEST = "b6cf9a0a6fe4637fbb2b382d77063ba7375f4c9252535ef7bfeafadedb2d9b11"


def original_review():
    """Use exactly the V271 pre-observation strategy. No terminal or external data calls."""
    path = native.SOURCE
    root = path.parents[2]
    raw = subprocess.check_output(["git", "show", PIN+":"+path.relative_to(root).as_posix()], cwd=root)
    require(sha256(raw).hexdigest() == DIGEST, "frozen script mismatch")
    with TemporaryDirectory() as tmp:
        source = Path(tmp)/path.name
        source.write_bytes(raw)
        with patch.object(native, "SOURCE", source), patch.object(review271, "SOURCE", source):
            result = review271.inspect()
    require(result["script_sha256"] == DIGEST, "review fingerprint mismatch")
    return result


def broad(q, version, day, clock, fingerprint):
    folder = ROOT/("v"+str(version))/day
    if version == 116:
        folder = folder/"morning"
    rows = {}
    ticks = {}
    values = {}
    for request in manifest(folder, fingerprint):
        key = request["name"]
        code = key[:6]
        if not key.endswith("_minute.json") or code == q.ETF:
            continue
        require(code in q.STOCKS and code not in rows and key == code+"_minute.json", "invalid archive member")
        rows[code] = read_one(q, folder, request, code, day, clock, 1000, "_minute.json")
        data = (folder/key).read_bytes()
        require(sha256(data).hexdigest() == request["sha256"], "changed while reading")
        decoded = decode(json.loads(data), code, day, 1000)
        values[code] = decoded[0]
        ticks[code] = decoded[1]
    require(set(rows) == set(q.STOCKS), "incomplete 105")
    return dict(rows=rows, ticks=ticks, values=values)


def quote(group, code):
    value = group["values"][code]
    return dict(close=float(value["close"]), volume=value["volume"], ref=float(value["reference"]))


def row(q, group, code, side, scale=1):
    tick = dict(group["ticks"][code])
    for key in ["askVol", "bidVol"]:
        tick[key] = [v*scale for v in tick[key]]
    end = datetime.fromisoformat(group["rows"][code]["end"]).replace(tzinfo=None)
    return q.book_rows({q.symbol(code): tick}, {code: quote(group, code)}, end, side)[code]


def audit(q, groups, label):
    cases = []
    first = groups[0]
    for code, reference in first["rows"].items():
        require(all(code in x["ticks"] for x in groups), "missing tick")
        timely = all(x["rows"][code]["status"] == "ok" for x in groups)
        require(all(x["values"][code][key] == first["values"][code][key]
                    for key in ("reference", "close", "volume", "turnover") for x in groups) or not timely,
                "revised pair outside V272")
        qty = reference["lots"]*100
        for side in [1, -1]:
            name = "buy" if side > 0 else "sell"
            start = row(q, first, code, side)
            for i, group in enumerate(groups):
                current = row(q, group, code, side)
                result = q.depth_check(current, start, qty)
                rec = dict(sample=label, code=code, side=name, read=i+1, status="time")
                cases.append(rec)
                if not timely:
                    if i == 1 or reference["status"] != "ok":
                        require(result is None, "invalid time accepted")
                    continue
                expected = coverage(side, reference[name+"_limit"], reference["lots"], group["ticks"][code])
                status = "short" if result["status"] == "ok" and not result["lots"] else result["status"]
                require(status == expected["status"] and result["total"] == expected["depth"]
                        and result["margin"] == expected["margin"] and (result["lots"] == 1) == expected["first"]
                        and result["top"] == group["rows"][code][name+"_top"], "V272 mismatch")
                scaled = q.depth_check(row(q, group, code, side, 100), row(q, first, code, side, 100), qty)
                require(scaled["shares"] == result["lots"] and scaled["total"] == result["total"]*100
                        and scaled["status"] == result["status"], "unit conversion mismatch")
                rec.update(status=status, qty=qty, lots=result["lots"], shares=result["shares"],
                           changed_level=result["lots"] != result["shares"],
                           changed_coverage=bool(result["lots"]) != bool(result["shares"]))
    return cases


def example(q, first, second):
    codes = first["groups"]["jump"]
    require(codes == second["groups"]["jump"] and len(codes) == 5, "different targets")
    quotes = {code: quote(first, code) for code in codes}
    state = dict(day="20261228", mode="jump", targets=codes, opening={}, positions={}, orders={}, exhausted=[],
                 exposure=1., last=39, budget=None, refill=False, halt="", refs={c: v["ref"] for c, v in quotes.items()})
    preview = dict(orders=q.propose(state, 41, quotes, 50000., {}))
    books = [dict(status="ok", book={c: row(q, g, c, 1) for c in codes}) for g in (first, second)]
    parts = ["""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>原105股 · 五档复读示例</title>
<style>body{max-width:980px;margin:30px auto;padding:0 14px;background:#f4f7fa;color:#203548;
font:16px/1.65 "Microsoft YaHei",sans-serif}h1{font-size:26px;margin:4px 0}p{margin:9px 0}
small,th{color:#486177;font-weight:400}summary{font-weight:bold;color:#116759;cursor:pointer;margin:14px 0 6px}
div{overflow:auto;background:#fff;border-top:3px solid #147664;padding:10px 14px}
table{border-collapse:collapse;width:100%;white-space:nowrap;font-size:15px}
th,td{padding:7px 8px;text-align:right;border-bottom:1px solid #e7edf3}
td:first-child,th:first-child{text-align:left}strong{color:#a04515}</style>
<body><small>2026-12-28　/　腾讯公开留档　/　急涨条件演示 · 当日未触发</small>
<h1>固定第一次的限价与股数，再看一分钟后的卖盘</h1>
<p>以 10:07 分时、空仓 5 万元试算。两次均无真实委托。按手解释时，600570 试算 300 股，
卖一由 69 手降至 2 手，须继续看后续档位。按股列展示误读单位的影响。</p>"""]
    for i, item in enumerate(books):
        parts.append(q.depth_panel(item, books[0] if i else None, preview).replace(
            "<summary>", "<summary>10:0{}　".format(8+i)))
    parts.append("<p>余量按原限价和本次盘口边界计算。这里未验证交易端单位、下单时点或成交。</p></body></html>")
    (OUT/"example_depth.html").write_text("".join(parts), encoding="utf8")


def run():
    q = native.strategy()
    require(q.MODE == "OBSERVE" and not q.ACCOUNT and not q.LIVE_CAPITAL, "observation only")
    OUT.mkdir(exist_ok=True, parents=True)
    cases = []
    for label, a, b in PAIRS:
        first = batch(q, a, label)
        second = batch(q, b, label)
        cases.extend(audit(q, [first, second], str(label)))
        if label == 1007:
            example(q, first, second)
    for spec in FULL:
        cases.extend(audit(q, [broad(q, *spec)], spec[1]))
    require(len(cases) == 47*4+315*2, "scope changed")
    pd.DataFrame(cases).convert_dtypes().to_csv(OUT/"details.csv", index=False)
    summary = []
    for sample in sorted({r["sample"] for r in cases}):
        for side in ["buy", "sell"]:
            rows = [r for r in cases if r["sample"] == sample and r["side"] == side]
            record = dict(sample=sample, side=side, cells=len(rows))
            for key in ["time", "zero", "empty", "outside", "unreachable", "short", "ok"]:
                record[key] = sum(r["status"] == key for r in rows)
            for key in ["changed_level", "changed_coverage"]:
                record[key] = sum(r.get(key, False) for r in rows)
            summary.append(record)
    table = pd.DataFrame(summary)
    table.to_csv(OUT/"depth.csv", index=False)
    print(table.to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--review271", action="store_true", help="use the V271 registered script for the V265 archive")
    if parser.parse_args().review271:
        print(json.dumps(original_review(), ensure_ascii=False, indent=2, allow_nan=False))
    else:
        run()
