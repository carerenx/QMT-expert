# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_close298.py。见V298.md。离线读取V279五个批次，不下载、不交易。
# 复核同标签和原十点条件，以12月31日收盘滚动20日，封存下一交易日条件顺序。持仓未知。
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pandas as pd

import capture279 as c
import check_close264 as history
import check_close278 as prior
from check_preopen255 import digest, encode
from counter_quote_core import select, snap
from observation_core import require

HERE = Path(__file__).resolve().parent
OUT = c.OUT.parent/"v298"
NEXT = "2027-01-04"
SEAL = "196504839d5d54f7cfd006835409a0171ca5a1138a3d2c0d58287c08da27b3f6"
SIDES = ("dip", "jump")
STAGES = ("early", "morning", "first", "second", "close")


def windows(plan, refs):
    result = c.replay(plan, refs)
    report = result[1]
    require(report["status"] == dict.fromkeys(STAGES, "ok") and not report["errors"] and
            not report["orders_allowed"] and report["hold_state"] == "unknown", "five windows not passed")
    df = pd.read_csv(HERE/"V297_stages.csv")
    rows = []
    for stage, count in zip(STAGES, (106, 212, 20, 20, 424), strict=True):
        record = c.read(c.OUT/stage/"finish.json")
        require(record["source"]["count"] == count and record["status"] == "ok", stage+" count or status")
        elapsed = datetime.fromisoformat(record["finished"])-datetime.fromisoformat(record["started"])
        row = dict(stage=stage, count=count, start=record["started"], finish=record["finished"],
                   seconds=elapsed.total_seconds(), source=record["source"]["seal"], result=record["result"])
        if stage == "close":
            require(row["source"] == SEAL, "close manifest changed")
        else:
            require(df[df.stage == stage].to_dict("records") == [row], "morning audit changed")
        rows.append(row)
    return result[0], report["results"], pd.DataFrame(rows)


def price(folder, code):
    rows = c.read(folder/(code+"_five.json"))
    match = [r for r in rows if r["day"] == c.DAY+" 10:00:00"]
    require(len(match) == 1, "five-minute gap "+code)
    value = Decimal(str(match[0]["close"]))
    require(value.is_finite() and value > 0, "invalid price "+code)
    return value


def diagnostics(data):
    results = []
    late = {}
    for code in c.CODES:
        tape = select(c.read(data["close"]/(code+"_minute.json")), code, c.DAY)
        for stage, label in c.INDEX.items():
            earlier = data[stage] if stage == "early" else data[stage]["values"]
            if code not in earlier:
                continue
            point = snap(tape, c.DAY, label)
            row = prior.revisions(code, earlier[code], point)
            if stage == "first":
                late[code] = point
            results.append(dict(stage=stage, **row))
        original = data["morning"][0][code]
        after = snap(tape, c.DAY, 30)
        change = prior.revisions(code, original, after)
        pair = prior.pair_change(original["close"], after["close"], price(c.folder("morning"), code),
                                 price(data["close"], code))
        results.append(dict(stage="morning", **change, **pair))
    frame = pd.DataFrame(results)
    require(not frame.duplicated(["stage", "code"]).any() and
            frame.stage.value_counts().to_dict() == dict(early=106, morning=106, first=20, second=20),
            "unexpected coverage")
    return frame, late


def reprice(q, reports, newer, late, refs):
    original = reports["morning"]
    summary = []
    for side in SIDES:
        names = original["groups"][side][:5]
        require(len(names) == 5 and set(names) <= set(late), "missing original group")
        quotes = {code: dict(close=float(late[code]["close"]), volume=late[code]["volume"],
                             ref=float(late[code]["reference"])) for code in names}
        state = dict(day=c.DAY.replace("-", ""), mode=side, targets=names, opening={}, positions={}, last=39,
                     halt="", budget=None, exhausted=[], orders={}, refill=False, exposure=.5 if side == "dip" else 1.,
                     refs={code: v["ref"] for code, v in quotes.items()})
        test = q.propose(state, 41, quotes, 50000., {})
        amounts = {v["code"]: v["qty"] for v in test}
        for code in names:
            expected = reports["first"][side]["evidence"][code]["shares"]
            summary.append(dict(side=side, code=code, first=expected, repriced=amounts.get(code, 0),
                                same_targets=names == newer["groups"][side][:5] == newer["five"]["groups"][side][:5],
                                same_direction=original["conditional"] == newer["conditional"],
                                same_ref=late[code]["reference"] == refs[code]))
    return pd.DataFrame(summary)


def roll(plan, data, q):
    old = prior.c.ladder()
    baseline = prior.previous_history(old, q)
    last = prior.verify_windows(old)["close"]
    previous = history.checked_history(baseline, prior.c.DAY, last, history.SOURCE, history.DAY, set())[0]
    require(digest(encode(previous)) == plan["prior_digest"], "prior history changed")
    frozen = history.conditional_plan(q, previous, old, prior.c.DAY, c.DAY, "2026-12-03")
    require(all(plan[k] == v for k, v in frozen[0].items()), "V278 plan did not reproduce")
    require(digest(frozen[1].to_csv(index=False, lineterminator="\n").encode()) == c.QUEUE, "V278 queue changed")
    updated = history.checked_history(previous, c.DAY, data["close"], last, prior.c.DAY, set())
    coverage = updated[1]
    require(len(coverage) == 106 and coverage.daily_checked.all() and coverage.five_pair_checked.all()
            and coverage.grid.eq(241).all() and coverage.daily_overlap.eq(20).all(), "coverage")
    prepared = history.conditional_plan(q, updated[0], plan, c.DAY, NEXT, "2026-12-04")
    require(len(prepared[1]) == 105 and all(len(set(prepared[0][s])) == 105 for s in SIDES), "incomplete ranking")
    return prepared[0], prepared[1], coverage, updated[0]


def run():
    require(__debug__, "assertions required")
    cfg = c.inputs()
    plan = cfg[0]
    archive = windows(*cfg)
    data = archive[0]
    report = archive[1]
    records = archive[2]
    output = diagnostics(data)
    revised = output[0]
    print(revised.groupby("stage")[["reference", "close", "volume", "turnover", "cumulative_volume",
                                    "cumulative_amount", "buy", "sell", "lots"]].sum().to_string())
    pairs = revised[revised.stage == "morning"]
    print(pairs.outcome.value_counts().to_dict())
    print(pairs[["sina_changed", "gap_changed", "direction_changed"]].sum().to_dict())
    newer = c.review265.morning(plan, data["close"], day=c.DAY, both=True)
    q = c.model()
    check = reprice(q, report, newer[1], output[1], cfg[1])
    print("unchanged", (check["first"] == check.repriced).sum(), check.same_targets.all(), check.same_direction.all())
    prepared = roll(plan, data, q)
    last = records.iloc[-1]
    next_plan = dict(prepared[0], seal=SEAL, requests=int(last["count"]), start=last["start"], end=last["finish"],
                     archive_passed=True, morning_passed=True, orders_allowed=False)
    second = windows(*c.inputs())
    require(second[1] == report and records.equals(second[2]), "archive changed during review")
    OUT.mkdir(exist_ok=True)
    for name, table in (("coverage", prepared[2]), ("revisions", revised), ("stages", records),
                        ("shares", check), ("queue", prepared[1])):
        body = table.to_csv(index=False, lineterminator="\n").encode()
        prior.save_once(OUT/(name+".csv"), body)
    prior.save_once(OUT/"plan.json", encode(next_plan))
    print("vol gap", prepared[2].volume_gap.max(), "verified", c.base.now().isoformat(),
          digest(encode(next_plan)), digest((OUT/"queue.csv").read_bytes()))
    for side in SIDES:
        print(side, next_plan[side][:10], next_plan[side+"_previous"][:5])
    print({k: next_plan[k] for k in ("previous_close", "dip_ratio", "jump_ratio", "dip_max", "jump_min")})


if __name__ == "__main__":
    run()
