# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_morning277.py. Read saved morning files only. See V277.md."""
from datetime import datetime, timedelta
from decimal import Decimal
from hashlib import sha256
import json

import pandas as pd

import capture265 as c
import review265
import review271
from check_depth273 import original_review
from check_pairs272 import coverage
from check_qmt253 import strategy
from counter_quote_core import select, snap
from main_data import ROOT
from observation_core import require
from paired_core import parse_pair


OUT = ROOT/"v277"
SEALS = {
    "early": "b6e15f9f4d6c664e23b4c89a29b0e97d49870f1d8c8044417ad047c4f30ef26a",
    "morning": "4b2e50b69c814f6117cfa1ee74d4357588bd246278f694bcb7e60196b8760dca",
    "first": "e49c1f595c93f36292725d67bbabc162119ade55fa85d1501f257715d115ca96",
    "second": "ea4da9658a7b55cfd62c8b7c9887d72cab22bf9572fd42a9d8354a1bb27a4103",
}


def inspect_body(body, expected):
    require(sha256(body).hexdigest() == expected, "response changed")
    if not body:
        return "empty", None
    try:
        return "parsed", json.loads(body)
    except (ValueError, UnicodeError):
        return "malformed", None


def morning_files(directory, window):
    header = (directory/"archive.json").read_bytes()
    raw = (directory/"requests.jsonl").read_bytes()
    seal = sha256(header+raw).hexdigest()
    require(seal == SEALS["morning"] == (directory/"seal.txt").read_text(), "manifest changed")
    info = json.loads(header)
    require(not (directory/"record.json").exists() and info["usage"] == "archive_only"
            and info["reason"] == "missed" and info["day"] == c.DAY and info["kind"] == "morning",
            "wrong archive")
    start = datetime.fromisoformat(info["started"])
    before = datetime.fromisoformat(window["started"])
    after = datetime.fromisoformat(window["finished"])
    require(c.inside("morning", before) and c.inside("morning", after) and before <= start <= after,
            "outside original window")
    expected = c.archive125.jobs("morning")
    values = {}
    rows = []
    for line in raw.splitlines():
        request = json.loads(line)
        name = request["name"]
        require(name in expected and name not in values and request.get("url") == expected[name] and
                "error" not in request, "wrong or missing request")
        a = datetime.fromisoformat(request["start"])
        b = datetime.fromisoformat(request["end"])
        require(start <= a <= b <= after and c.inside("morning", a) and c.inside("morning", b), "wrong clock")
        body = (directory/name).read_bytes()
        result = inspect_body(body, request["sha256"])
        values[name] = result[1]
        rows.append(dict(file=name, status=result[0], size=len(body), start=request["start"], end=request["end"]))
    require(values.keys() == expected.keys() and len(rows) == 212, "scope mismatch")
    pairs = []
    for code in c.CODES:
        minute = values[code+"_minute.json"]
        five = values[code+"_five.json"]
        record = dict(code=code, minute_ok=False, pair_ok=False, equal_close=False, issue="")
        try:
            point = snap(select(minute, code, c.DAY), c.DAY, 30)
            record["minute_ok"] = True
            if five is None:
                record["issue"] = "missing_five"
            else:
                value = parse_pair(code, c.DAY, minute, five)
                require(point["volume"] == value[1] and float(point["close"]) == value[2], "minute mismatch")
                record.update(pair_ok=True, equal_close=value[2] == value[3])
        except (ValueError, TypeError, IndexError, KeyError, ArithmeticError) as exc:
            record["issue"] = type(exc).__name__
        pairs.append(record)
    return pd.DataFrame(rows), pd.DataFrame(pairs), values


def clocks(start, end, tag):
    a = datetime.fromisoformat(start)
    b = datetime.fromisoformat(end)
    require(a.utcoffset() == b.utcoffset() == timedelta(hours=8) and a <= b, "request time invalid")
    stamp = datetime.fromisoformat(c.DAY+"T"+tag+"+08:00")
    require(a.date() == b.date() == stamp.date() and stamp <= b, "source time invalid")
    return dict(crossed=a.minute != b.minute or a.hour != b.hour,
                request_ms=(b-a).total_seconds()*1000, before_s=(a-stamp).total_seconds(),
                lag_s=(b-stamp).total_seconds(), prior=stamp.replace(second=0) < a.replace(second=0, microsecond=0))


def archived_books(q, plan, samples, pinned):
    groups = []
    times = []
    for stage in ("first", "second"):
        group = review271.batch(q, plan, stage, samples[stage])
        groups.append(group)
        for req in review265.read_json(c.OUT/stage/"requests.json"):
            code = req["code"]
            if code == q.ETF:
                continue
            rec = group["rows"][code]
            require(rec["status"] in ("ok", "prior"), "unverified book")
            audit = clocks(req["start"], req["end"], rec["tag"])
            require(not audit["crossed"] and audit["prior"] == (rec["status"] == "prior")
                    and abs(audit["lag_s"]-rec["lag"]) < 1e-6, "clock disagreement")
            times.append(dict(stage=stage, code=code, tag=rec["tag"], **audit))
    frame = pd.DataFrame(times)
    require(len(frame) == 38 and not frame.duplicated(["stage", "code"]).any(), "wrong clock coverage")
    matches = review271.compare(*groups)
    rows = []
    for code, rec in matches.items():
        if rec["status"] != "ok":
            continue
        require(rec["lots"] > 0, "zero capacity in paired cohort")
        for side in (1, -1):
            name = "buy" if side > 0 else "sell"
            fixed = rec[name]
            checks = [coverage(side, fixed["limit"], rec["lots"], g["ticks"][code]) for g in groups]
            require([r["depth"] for r in checks] == fixed["depth"] and
                    [r["margin"] for r in checks] == fixed["margin"] and
                    [r["status"] == "ok" for r in checks] == fixed["enough"], "different book result")
            rows.append(dict(code=code, side=name, first_top=checks[0]["first"], second_top=checks[1]["first"],
                             first_full=fixed["enough"][0], second_full=fixed["enough"][1],
                             depth_changed=fixed["depth"][0] != fixed["depth"][1],
                             margin_changed=fixed["margin"][0] != fixed["margin"][1]))
    pairs = pd.DataFrame(rows)
    summary = []
    for name, block in pairs.groupby("side"):
        item = dict(side=name, pairs=len(block), first_top=block.first_top.sum(), second_top=block.second_top.sum(),
                    lost_top=(block.first_top & ~block.second_top).sum(),
                    gained_top=(~block.first_top & block.second_top).sum(), first_full=block.first_full.sum(),
                    second_full=block.second_full.sum(), depth_changed=block.depth_changed.sum(),
                    margin_changed=block.margin_changed.sum())
        require(item["pairs"] == pinned["comparable"] and item["depth_changed"] == pinned[name]["fixed_depth_changed"]
                and item["margin_changed"] == pinned[name]["fixed_margin_changed"], "registered result differs")
        summary.append(item)
    return frame, pairs, pd.DataFrame(summary)


def earlier_points(stage, codes):
    raw = (c.OUT/stage/"requests.json").read_bytes()
    require(sha256(raw).hexdigest() == SEALS[stage], "different later manifest")
    rows = json.loads(raw)
    require([r["code"] for r in rows] == codes, "different later names")
    result = {}
    for r in rows:
        code = r["code"]
        body = (c.OUT/stage/(code+".json")).read_bytes()
        content = inspect_body(body, r["sha256"])
        require(content[0] == "parsed", "no later quote")
        result[code] = snap(select(content[1], code, c.DAY), c.DAY, 30)
    return result


def compare_ten(initial, first, second, other):
    require(all(x["label"] == "1000" for x in (initial, first, second)), "not ten o'clock")
    item = {}
    for key in ("reference", "close", "volume", "turnover"):
        item[key+"_changed"] = not initial[key] == first[key] == second[key]
    item["five_available"] = other is not None
    for name, point in [("original", initial), ("first", first), ("second", second)]:
        item[name+"_diff"] = other is not None and point["close"] != other
    return item


def repeated_ten(values, plan, pairs):
    codes = c.names("first", plan)
    first = earlier_points("first", codes)
    second = earlier_points("second", codes)
    checked = set(pairs.loc[pairs.pair_ok, "code"])
    rows = []
    for code in codes:
        minute = values[code+"_minute.json"]
        initial = snap(select(minute, code, c.DAY), c.DAY, 30)
        other = None
        if code in checked:
            five = values[code+"_five.json"]
            entry = next(t for t in five if t["day"] == c.DAY+" 10:00:00")
            other = Decimal(str(entry["close"]))
        result = compare_ten(initial, first[code], second[code], other)
        rows.append(dict(code=code, **result))
    return pd.DataFrame(rows)


def run():
    plan = c.ladder()
    q = strategy()
    require(q.MODE == "OBSERVE" and not q.ACCOUNT and q.LIVE_CAPITAL == 0, "read only")
    pinned = original_review()
    current = review271.inspect()
    require({k: v for k, v in pinned.items() if k != "script_sha256"} ==
            {k: v for k, v in current.items() if k != "script_sha256"}, "review mismatch")
    require(not pinned["errors"] and not pinned["timely_38"] and "conditional_direction" not in pinned and
            not any(s+"_case" in pinned for s in c.SIDES), "no signal or order scenario on failed morning")
    samples = {}
    windows = []
    for stage, seal in SEALS.items():
        actual = review265.sampled(stage, plan)
        record = review265.read_json(c.OUT/stage/"finish.json")
        row = dict(stage=stage, start=record["started"], finish=record["finished"], status=actual[0],
                   archive_files=0, parsed=0, seal=seal)
        if stage == "morning":
            require(actual[0] == "failed" and actual[1] is None, "unexpected official status")
            audit = morning_files(c.archive125.OUT/c.DAY/stage, record)
            files = audit[0]
            quotes = audit[1]
            row.update(archive_files=len(files), parsed=files.status.eq("parsed").sum())
        else:
            require(actual[0] == "ok" and record["seal"] == seal, "stage changed")
            samples[stage] = actual[1]
            row.update(archive_files=len(actual[1]), parsed=len(actual[1]))
        windows.append(row)
    require(not review265.revisions(samples["first"], samples["second"]), "different minute label values")
    ten = repeated_ten(audit[2], plan, quotes)
    books = archived_books(q, plan, samples, pinned)
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(windows).to_csv(OUT/"windows.csv", index=False)
    ten.to_csv(OUT/"ten.csv", index=False)
    print("same label revisions", ten.drop(columns=["code"]).sum().to_dict())
    files.to_csv(OUT/"sources.csv", index=False)
    quotes.to_csv(OUT/"pairs.csv", index=False)
    books[0].to_csv(OUT/"clock.csv", index=False, float_format="%.6f")
    books[1].to_csv(OUT/"details.csv", index=False)
    books[2].to_csv(OUT/"coverage.csv", index=False)
    print("early", c.order_hint(plan, samples["early"])["qualified"])
    print("files", files.status.value_counts().to_dict())
    print(files.loc[files.status != "parsed"].to_string(index=False))
    print("morning", quotes[["minute_ok", "pair_ok", "equal_close"]].sum().to_dict())
    print(quotes.loc[~quotes.pair_ok].to_string(index=False))
    print(books[0].groupby(["stage", "prior"]).agg(n=("code", "size"), slowest_ms=("request_ms", "max"),
          min_before=("before_s", "min"), max_before=("before_s", "max"), cross=("crossed", "sum")).to_string())
    print(books[2].to_string(index=False))
    print(books[1].loc[books[1].first_top != books[1].second_top].to_string(index=False))


if __name__ == "__main__":
    run()
