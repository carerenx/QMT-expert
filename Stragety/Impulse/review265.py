# -*- coding: utf-8 -*-
"""python Stragety/Impulse/review265.py. Offline validation of the single-day samples. See V265.md."""
from datetime import datetime
from decimal import Decimal
import json

import capture265 as c
from counter_quote_core import limits, select, snap
from observation_core import require
from paired_core import parse_pair


def read_json(path):
    return json.loads(path.read_bytes())


def sampled(stage, plan):
    folder = c.OUT/stage
    if not (folder/"finish.json").exists():
        return ("incomplete" if folder.exists() else "unclaimed"), None
    record = read_json(folder/"finish.json")
    opening = read_json(folder/"start.json")
    require(opening == {k: record[k] for k in ("stage", "started", "prior", "program")}
            and record["stage"] == stage and record["prior"] == c.PRIOR and record["program"] == c.program(),
            "changed stage identity")
    if record["status"] != "ok":
        return record["status"], None
    a = datetime.fromisoformat(record["started"])
    b = datetime.fromisoformat(record["finished"])
    require(a <= b and c.inside(stage, a) and c.inside(stage, b), "outside window")
    external = stage in c.OFFICIAL_ENTRY
    source = c.archive125.OUT/c.DAY/stage if external else folder
    seal = (source/"seal.txt").read_text().strip()
    require(seal == record["seal"], "different source seal")
    if external:
        count = c.archive125.check((c.DAY, stage))
        requests = [json.loads(x) for x in (source/"requests.jsonl").read_bytes().splitlines()]
        result = source
    else:
        requests = read_json(folder/"requests.json")
        result = c.read_batch(stage, folder, plan)
        count = len(result)
        derived = c.order_hint(plan, result) if stage == "early" else {}
        require(read_json(folder/"result.json") == dict(derived, count=count, prior=c.PRIOR, seal=seal),
                "changed calculation")
    require(record["count"] == count == len(requests), "wrong count")
    for row in requests:
        require(a <= datetime.fromisoformat(row["start"]) <= datetime.fromisoformat(row["end"]) <= b,
                "outside claimed request period")
    return "ok", result


def morning(plan, folder, *, day=c.DAY, both=False):
    require(plan["day"] == day, "morning date mismatch")
    primary = {}
    cross = {}
    for code in c.CODES:
        raw = read_json(folder/(code+"_minute.json"))
        five = read_json(folder/(code+"_five.json"))
        pair = parse_pair(code, day, raw, five)
        value = snap(select(raw, code, day), day, 30)
        match = [r for r in five if r["day"] == day+" 10:00:00"]
        require(len(match) == 1 and float(value["close"]) == pair[2] and value["volume"] == pair[1],
                "minute fields differ")
        primary[code] = value
        cross[code] = dict(value, close=Decimal(str(match[0]["close"])))
    estimates = [c.order_hint(plan, source) for source in (primary, cross)]
    require(all(x["qualified"] >= 5 for x in estimates), "fewer than five eligible stocks")
    require(estimates[0]["conditional"] == estimates[1]["conditional"], "direction disagreement")
    for s in c.SIDES:
        require(estimates[0]["groups"][s][:5] == estimates[1]["groups"][s][:5], "candidate disagreement "+s)
    if both:
        different = sum(primary[k]["close"] != cross[k]["close"] for k in primary)
        return primary, dict(estimates[0], five=estimates[1], different_prices=different)
    return primary, estimates[0]


def revisions(first, second):
    require(first.keys() == second.keys() and len(first) == 20, "scope changed")
    changes = {}
    for code, x in first.items():
        y = second[code]
        require(x["label"] == y["label"] == "1009" and x["reference"] == y["reference"], "bad reference or time")
        fields = [k for k in ("close", "volume", "turnover") if x[k] != y[k]]
        if code != "510300":
            original = limits(x)
            updated = limits(y)
            fields += [k for k in ("lots", "buy", "sell") if original[k] != updated[k]]
        if fields:
            changes[code] = fields
    return changes


def inspect():
    plan = c.ladder()
    report = dict(day=c.DAY, hold_state="unknown", orders_allowed=False, status={}, errors={})
    good = {}
    for stage in c.CLOCK:
        try:
            value = sampled(stage, plan)
            report["status"][stage] = value[0]
            if value[0] == "ok":
                good[stage] = value[1]
            elif value[0] in ("failed", "late"):
                info = read_json(c.OUT/stage/"finish.json")
                report["errors"][stage] = info.get("error", value[0])
        except Exception as exc:
            report["status"][stage] = "invalid"
            report["errors"][stage] = str(exc)
    if "early" in good:
        report["early"] = c.order_hint(plan, good["early"])
    if "morning" in good:
        try:
            check = morning(plan, good["morning"])
            report["ten"] = check[1]
            if "early" in good:
                require(all(x["reference"] == check[0][k]["reference"] for k, x in good["early"].items()),
                        "different morning references")
                report["hypothetical_overlap"] = {s: len(set(report["early"]["groups"][s][:5])
                                                       & set(check[1]["groups"][s][:5])) for s in c.SIDES}
        except Exception as exc:
            report["errors"]["ten"] = str(exc)
    if "first" in good and "second" in good:
        try:
            report["changes"] = revisions(good["first"], good["second"])
            if "close" in good:
                late = {k: snap(select(read_json(good["close"]/(k+"_minute.json")), k, c.DAY), c.DAY, 39)
                        for k in good["first"]}
                report["first_vs_close"] = revisions(good["first"], late)
                report["second_vs_close"] = revisions(good["second"], late)
        except Exception as exc:
            report["errors"]["changes"] = str(exc)
    report["verified_all"] = len(good) == len(c.CLOCK) and not report["errors"]
    return report


if __name__ == "__main__":
    print(json.dumps(inspect(), ensure_ascii=False, indent=2))
