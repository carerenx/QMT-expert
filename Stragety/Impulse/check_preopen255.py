# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_preopen255.py [seal]. Independent 2026-12-29 review. See V255.md."""
from fractions import Fraction
from hashlib import sha256
import json
import math
import sys

import pandas as pd

from check_qmt253 import strategy
from close_chain import roll
from observation_core import require
from paired_core import decide
from snapshot115 import RAW as SEED_DIR
from snapshot255 import CODES, OUT, PREV, RAW, inside, manifest, now
from watch_queue_core import initial, prepare_day
from watch_review_core import limits

TODAY = "2026-12-29"
ARCHIVE = "9f48b6ec8956e40669b0b9b4d6a9295f6ca0a10d348bb40d5faad2d04a7d9946"
PARENT = "42dde0d5f5f114b264bfa43b2e79620dfc3aa86db1c452f2ddd6392abd79c99e"
SEED = "eb5f2e302c3993344ac2a7345cc9dfa963644a6541cff50508176b2d5e5b8354"
EARLY = OUT.parent / "v116" / PREV / "morning"


def digest(raw):
    return sha256(raw).hexdigest()


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()


def prior_data():
    evidence = manifest()
    require(evidence == (OUT / "manifest.json").read_bytes() and digest(evidence) == ARCHIVE, "late archive changed")
    seed = (SEED_DIR.parent / "reconstruction.json").read_bytes()
    record = (EARLY / "record.json").read_bytes()
    requests = (EARLY / "requests.jsonl").read_bytes()
    require(digest(seed) == SEED and digest(record) == PARENT, "wrong seed or morning")
    require(digest(requests) == json.loads(record)["manifest"] and len(requests.splitlines()) == 212, "morning files")
    for line in requests.splitlines():
        item = json.loads(line)
        require(digest((EARLY / item["name"]).read_bytes()) == item["sha256"], "morning body changed")
    data = {k: json.loads(seed)[k] for k in ("prior", "codes", "state")}
    require(data["codes"] == CODES and len(set(CODES)) == 106, "universe")
    data["sessions"] = data["prior"]["dates"] + [PREV]
    result = decide(data, lambda c, k: json.loads((EARLY / f"{c}_{k}.json").read_bytes()))
    require(result == json.loads(record)["payload"] and result["state"]["mode"] == "cash", "morning mismatch")
    # In memory only. No official chain writes, stage advancement or implied collection at the close.
    return roll(data, result, SEED_DIR, EARLY, RAW)


def interval(ref):
    """Open price and return bounds, evaluated on a one-cent grid under an unchanged reference."""
    cents = Fraction(str(ref)) * 100
    require(cents > 0, "nonpositive price")
    lower = max(301, math.floor(cents * Fraction(907, 1000)) + 1)
    upper = min(8999, math.ceil(cents * Fraction(1093, 1000)) - 1)
    return (lower, upper) if lower <= upper else None


def native(q, prior, field, ref):
    history = {c: [(prior["close"][i][j], prior["reference"][i][j], prior[field][i][j])
                   for i in range(20)] for j, c in enumerate(CODES)}
    dates = [day.replace("-", "") for day in prior["dates"]]
    return q.watch_plan(TODAY.replace("-", ""), dates, history, ref, None)


def build():
    seed = json.loads((SEED_DIR.parent / "reconstruction.json").read_bytes())
    latest = prior_data()
    prior = latest["prior"]
    require(prior["dates"] == seed["prior"]["dates"][1:] + [PREV], "calendar mismatch")
    data = {k: latest[k] for k in ("prior", "state", "codes")}
    data["sessions"] = prior["dates"] + [TODAY]
    plan = prepare_day(data, initial(seed["prior"]))
    require(not plan["uncertain"] and not plan["guide"]["review_prices"], "ambiguous qualification or boundary")
    q = strategy()
    require(q.STOCKS == sorted(CODES[1:]), "native universe")
    prices = dict(zip(CODES, prior["close"][-1], strict=True))
    reference = prices[q.ETF]
    cut = limits(prior)
    scores = {}
    for bound in ("turnover", "upper"):
        arm = native(q, prior, bound, reference)
        for mode in ("dip", "jump"):
            require(arm[mode] == plan["queues"][bound][mode]["order"], "rank mismatch")
        for j, key in enumerate(("below", "above")):
            require(abs(arm[key] - float(cut[j])) < 1e-12, "trigger mismatch")
        scores[bound] = arm
    low = scores["turnover"]
    high = scores["upper"]
    rows = []
    for c in q.STOCKS:
        span = interval(prices[c])
        row = dict(code=c, original_name=q.ORIGINAL_NAMES[c], prev_close=prices[c],
                   if_same_ref_min=span[0]/100 if span else "", if_same_ref_max=span[1]/100 if span else "",
                   median_low=round(low["amounts"][c], 2), median_high=round(high["amounts"][c], 2),
                   weekly=int(c in plan["watch"]))
        for mode in ("dip", "jump"):
            require(low[mode] == high[mode], "turnover bounds disagree")
            names = low[mode]
            viable = [x for x in names if interval(prices[x])]
            row[mode] = names.index(c)+1 if c in names else ""
            row[mode+"_if_same_ref"] = viable.index(c)+1 if c in viable else ""
        rows.append(row)
    ratio = [str(x / Fraction(str(reference))) for x in cut]
    result = dict(study=255, asof=PREV, day=TODAY, parent=PARENT, source=ARCHIVE, orders_allowed=False,
                  status="independent_preopen", previous_close=reference, dip_ratio=ratio[0], jump_ratio=ratio[1],
                  revisions=latest["revisions"], max_share_gap=latest["volume_gap"], added=plan["added"],
                  guide=plan["guide"], dip=low["dip"], jump=low["jump"], weekly=plan["watch"],
                  prior_digest=digest(encode(prior)))
    return result, rows


def queue(rows):
    return pd.DataFrame(rows).to_csv(index=False, lineterminator="\n").encode("utf-8-sig")


def verify_or_seal(seal=False):
    result = build()
    payload = encode(result[0])
    table = queue(result[1])
    summary = {"plan": digest(payload), "queue": digest(table)}
    path = OUT / "preopen.json"
    if seal:
        require(inside(now()) and not path.exists(), "not a pre-open seal")
        for name, raw in (("plan.json", payload), ("queue.csv", table)):
            with (OUT / name).open("xb") as f:
                f.write(raw)
        stamp = now()
        require(inside(stamp), "too late")
        with path.open("xb") as f:
            f.write(encode(dict(summary, prepared=stamp)))
    record = json.loads(path.read_bytes())
    stamp = record.pop("prepared")
    require(inside(stamp) and stamp >= max(x["end"] for x in json.loads(manifest())), "bad creation time")
    require(summary == record and (OUT/"plan.json").read_bytes() == payload
            and (OUT/"queue.csv").read_bytes() == table, "pre-open ranking changed")
    return result


if __name__ == "__main__":
    require(sys.argv[1:] in ([], ["seal"]), "usage: check_preopen255.py [seal]")
    result = verify_or_seal(len(sys.argv) == 2)
    print((OUT/"preopen.json").read_text())
    print(result[0]["guide"])
    print(result[0]["revisions"], "max gap", result[0]["max_share_gap"])
    for mode in ("dip", "jump"):
        print(mode, result[0][mode][:10])
