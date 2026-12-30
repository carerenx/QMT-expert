# -*- coding: utf-8 -*-
"""python Stragety/Impulse/review271.py. Offline only. V271.md. No network or order submission."""
from hashlib import sha256
import json

import capture265 as c
import review265 as prior
from check_public270 import report
from check_qmt253 import SOURCE, strategy
from observation_core import require
from public_book_core import decode, depth, read_one


SLOTS = {"first": 1010, "second": 1011}


def batch(q, plan, stage, values, *, root=None, day=c.DAY):
    require(plan["day"] == day, "book date mismatch")
    folder = (c.OUT if root is None else root)/stage
    manifest = prior.read_json(folder/"requests.json")
    require([r["code"] for r in manifest] == c.names(stage, plan), "scope changed")
    rows = {}
    ticks = {}
    for item in manifest:
        code = item["code"]
        if code == "510300":
            continue
        row = read_one(q, folder, item, code, day, SLOTS[stage], 1009, ".json")
        rows[code] = row
        if row["status"] == "ok":
            body = (folder/(code+".json")).read_bytes()
            require(sha256(body).hexdigest() == item["sha256"], "changed quote")
            decoded = decode(json.loads(body), code, day, 1009)
            require(decoded[0] == values[code], "minute differs from verified batch")
            ticks[code] = decoded[1]
    require(len(rows) == 19, "wrong sample size")
    return dict(rows=rows, ticks=ticks, values=values)


def compare(first, second):
    one = first["rows"]
    two = second["rows"]
    require(set(one) == set(two), "different observation names")
    output = {}
    for code, a in one.items():
        b = two[code]
        if a["status"] != "ok" or b["status"] != "ok":
            output[code] = dict(status="untimed")
            continue
        if first["values"][code]["reference"] != second["values"][code]["reference"]:
            output[code] = dict(status="reference_changed")
            continue
        changes = dict(status="ok", lots=a["lots"])
        for side in [1, -1]:
            name = "buy" if side > 0 else "sell"
            fixed = a[name+"_limit"]
            available = depth(second["ticks"][code], side, fixed)
            margin = b[name+"_margin"] + side*(b[name+"_limit"]-fixed)
            changes[name] = dict(limit=fixed, margin=[a[name+"_margin"], margin],
                                 depth=[a[name+"_depth"], available],
                                 enough=[bool(a[name+"_enough"]), margin >= 0 and 0 < a["lots"] <= available])
        output[code] = changes
    return output


def scenario(q, mode, morning, first, comparisons, *, day=c.DAY, details=False):
    require(mode in c.SIDES, "unknown conditional direction")
    names = morning[1]["groups"][mode][:5]
    result = dict(hypothetical=True, slots=len(names), evidence={}, status="unavailable")
    missing = [code for code in names if code not in first["rows"]]
    if missing:
        result["missing"] = missing
        return result
    require(len(set(names)) == 5, "wrong targets")
    values = first["values"]
    changed = [code for code in ["510300"]+names
               if values[code]["reference"] != morning[0][code]["reference"]]
    if changed:
        result["changed_references"] = changed
        return result
    quotes = {code: dict(ref=float(values[code]["reference"]), close=float(values[code]["close"]),
                         volume=values[code]["volume"]) for code in names}
    state = dict(day=day.replace("-", ""), mode=mode, targets=names, opening={}, positions={},
                 last=39, halt="", budget=None, exhausted=[], orders={}, refill=False,
                 exposure=.5 if mode == "dip" else 1., refs={code: v["ref"] for code, v in quotes.items()})
    trial = q.propose(state, 41, quotes, 50000., {})
    orders = {o["code"]: o for o in trial}
    for code in names:
        data = first["rows"][code]
        check = dict(status="no_quantity")
        result["evidence"][code] = check
        if details:
            check["shares"] = orders[code]["qty"] if code in orders else 0
            check["book_status"] = data["status"]
        if code not in orders:
            continue
        check.update(status="unverified")
        if data["status"] != "ok":
            check["reason"] = data["status"]
            continue
        order = orders[code]
        lots = order["qty"] // 100
        require(lots > 0 and lots <= data["lots"] and order["qty"] == lots*100 and
                round(order["limit"]*100) == data["buy_limit"], "different size or limit")
        within = data["buy_margin"] >= 0
        top = within and data["buy_reaches"] and data["buy_top"] >= lots
        covered = within and data["buy_depth"] >= lots
        check.update(status="checked", within=within, top=bool(top), covered=covered)
        again = comparisons.get(code, {})
        if again.get("status") == "ok":
            unchanged = again["buy"]
            check["second_covered"] = unchanged["margin"][1] >= 0 and unchanged["depth"][1] >= lots
    seats = list(result["evidence"].values())
    result.update(status="calculated", positive=len(orders), checked=sum(x["status"] == "checked" for x in seats),
                  first_level=sum(bool(x.get("top")) for x in seats),
                  five_levels=sum(bool(x.get("covered")) for x in seats))
    return result


def inspect():
    q = strategy()
    require(q.MODE == "OBSERVE" and not q.ACCOUNT and q.LIVE_CAPITAL == 0., "observation only")
    plan = c.ladder()
    digest = sha256(SOURCE.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    result = dict(day=c.DAY, hold_state="unknown", orders_allowed=False, terminal_verified=False,
                  script_sha256=digest, plan_sha256=c.PRIOR, sample={}, windows={}, errors={})
    books = {}
    ten = None
    for stage in ["morning", *SLOTS]:
        try:
            sample = prior.sampled(stage, plan)
            result["windows"][stage] = sample[0]
            if sample[0] != "ok":
                continue
            if stage == "morning":
                ten = prior.morning(plan, sample[1])
                result["conditional_direction"] = ten[1]["conditional"]
            else:
                seen = batch(q, plan, stage, sample[1])
                books[stage] = seen
                info = report(list(seen["rows"].values()))
                info["issues"] = {k: [r["status"], r.get("tag"), r["reason"]]
                                  for k, r in seen["rows"].items() if r["status"] != "ok"}
                result["sample"][stage] = info
        except Exception as exc:
            result["errors"][stage] = str(exc)
    result["timely_38"] = all(result["sample"].get(k, {}).get("same") == 19 for k in SLOTS)
    checks = {}
    if len(books) == 2:
        checks = compare(books["first"], books["second"])
        pairs = [v for v in checks.values() if v["status"] == "ok"]
        result["comparable"] = len(pairs)
        result["references_changed"] = [k for k, row in checks.items() if row["status"] == "reference_changed"]
        for side in ["buy", "sell"]:
            def changed(field):
                return sum(v[side][field][0] != v[side][field][1] for v in pairs)
            result[side] = dict(fixed_depth_changed=changed("depth"), fixed_margin_changed=changed("margin"),
                                coverage_changed=changed("enough"),
                                lost=[k for k, v in checks.items() if v["status"] == "ok"
                                      and v[side]["enough"] == [True, False]])
    if ten is not None and "first" in books:
        for side in c.SIDES:
            try:
                result[side+"_case"] = scenario(q, side, ten, books["first"], checks)
            except Exception as exc:
                result["errors"][side] = str(exc)
    return result


if __name__ == "__main__":
    print(json.dumps(inspect(), ensure_ascii=False, indent=2, allow_nan=False))
