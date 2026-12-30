# -*- coding: utf-8 -*-
# 离线核验 python Stragety/Impulse/check_close278.py。只读12月30日原件，见V278.md。
# 复查同标签，滚动20日生成两列条件表。缺失不补，不推算当日触发、持仓或成交。
from decimal import Decimal

import pandas as pd

import capture265 as c
import check_close264 as history
import review265 as review
from check_morning277 import SEALS, morning_files
from check_preopen255 import digest, encode
from check_qmt253 import strategy
from counter_quote_core import limits, select, snap
from observation_core import require
from watch_close264 import render_page

OUT = c.OUT.parent/"v278"
NEXT = "2026-12-31"
SEAL = "f216b788b82dcadf4c4b8f73f931cdfe14ebcca3775e395a78b40b62aeb681b7"
INDICES = dict(early=3, morning=30, first=39, second=39)


def verify_windows(old):
    status = review.inspect()
    require(status["status"] == {s: "failed" if s == "morning" else "ok" for s in c.CLOCK}
            and set(status["errors"]) == {"morning"} and "ten" not in status and not status["verified_all"],
            "original result differs")
    require(not status["orders_allowed"] and status["hold_state"] == "unknown", "unexpected decision")
    samples = {}
    for name in c.CLOCK:
        record = review.read_json(c.OUT/name/"finish.json")
        sample = review.sampled(name, old)[1]
        if name == "morning":
            require(sample is None, "failed window changed")
            audit = morning_files(c.archive125.OUT/c.DAY/name, record)
            require(audit[0].loc[audit[0].status != "parsed", "file"].tolist() == ["600660_five.json"]
                    and audit[1].minute_ok.all() and audit[1].pair_ok.sum() == 105, "different gap")
            samples[name] = audit[2]
        else:
            require(record["seal"] == (SEAL if name == "close" else SEALS[name]), "unregistered archive")
            samples[name] = sample
    return samples


def five_price(bars):
    matches = [x for x in bars if x["day"] == c.DAY+" 10:00:00"]
    require(len(matches) == 1 and int(matches[0]["volume"]) > 0, "invalid five-minute sample")
    price = Decimal(matches[0]["close"])
    require(price.is_finite() and price > 0, "invalid price")
    return price


def pair_change(first, last, before, after):
    if before is None:
        return dict(sina_changed=None, unequal_before=None, unequal_after=None, gap_changed=None,
                    direction_changed=None, outcome="missing")
    x = first-before
    y = last-after
    return dict(sina_changed=before != after, unequal_before=x != 0, unequal_after=y != 0,
                gap_changed=x != y, direction_changed=x*y < 0,
                outcome=("different" if x else "new") if y else ("resolved" if x else "equal"))


def revisions(code, original, final):
    require(original["label"] == final["label"], "different minute")
    row = dict(code=code, label=original["label"])
    for k in ("reference", "close", "volume", "turnover", "cumulative_volume", "cumulative_amount"):
        row[k] = original[k] != final[k]
    if code != "510300" and original["label"] == "1009":
        for k in ("lots", "buy", "sell"):
            row[k] = limits(original)[k] != limits(final)[k]
    return row


def diagnostics(samples):
    rows = []
    morning = samples["morning"]
    source = samples["close"]
    for code in c.CODES:
        last = select(review.read_json(source/(code+"_minute.json")), code, c.DAY)
        for stage, index in INDICES.items():
            if stage == "morning":
                original = snap(select(morning[code+"_minute.json"], code, c.DAY), c.DAY, index)
            elif code in samples[stage]:
                original = samples[stage][code]
            else:
                continue
            point = snap(last, c.DAY, index)
            row = revisions(code, original, point)
            if stage == "morning":
                bars = morning[code+"_five.json"]
                before = five_price(bars) if bars is not None else None
                after = five_price(review.read_json(source/(code+"_five.json")))
                row.update(pair_change(original["close"], point["close"], before, after))
            rows.append(dict(stage=stage, **row))
    frame = pd.DataFrame(rows)
    require(frame.stage.value_counts().to_dict() == dict(early=106, morning=106, first=20, second=20)
            and not frame.duplicated(["stage", "code"]).any(), "coverage mismatch")
    return frame


def previous_history(old, q):
    history.verify_manifest(history.SOURCE)
    seed = history.prior_data()["prior"]
    previous = history.roll_close(seed)[0]
    require(old["prior_digest"] == digest(encode(previous)), "previous inputs changed")
    baseline = history.plan_next(q, previous, history.verify_or_seal()[0])
    require(dict(history.verify_manifest(history.SOURCE), **baseline[0]) == old, "V264 did not reproduce")
    return previous


def save_once(path, body):
    if path.exists():
        require(path.read_bytes() == body, "different sealed file "+path.name)
    else:
        c.write(path, body)


def run():
    require(__debug__, "source verification required")
    old = c.ladder()
    samples = verify_windows(old)
    frame = diagnostics(samples)
    OUT.mkdir(parents=True, exist_ok=True)
    frame.to_csv(OUT/"revisions.csv", index=False)
    print(frame.groupby("stage")[["reference", "close", "volume", "turnover", "cumulative_volume",
                                  "cumulative_amount", "lots", "buy", "sell"]].sum().to_string())
    pairs = frame.loc[frame.stage == "morning"]
    print(pairs.outcome.value_counts().to_dict())
    print(pairs[["sina_changed", "gap_changed", "direction_changed"]].sum().to_dict())
    q = strategy()
    require(q.MODE == "OBSERVE" and not q.ACCOUNT and q.LIVE_CAPITAL == 0, "observe only")
    previous = previous_history(old, q)
    source = samples["close"]
    rolled = history.checked_history(previous, c.DAY, source, history.SOURCE, history.DAY, set())
    coverage = rolled[1]
    require(len(coverage) == 106 and coverage.five_pair_checked.all(), "missing pair")
    prepared = history.conditional_plan(q, rolled[0], old, c.DAY, NEXT, "2026-12-03")
    record = review.read_json(c.OUT/"close/finish.json")
    plan = dict(prepared[0], seal=SEAL, requests=record["count"], start=record["started"],
                end=record["finished"], archive_passed=True, morning_passed=False, orders_allowed=False)
    require(review.sampled("close", old) == ("ok", source) and (source/"seal.txt").read_text() == SEAL,
            "close changed")
    coverage.to_csv(OUT/"coverage.csv", index=False)
    save_once(OUT/"queue.csv", prepared[1].to_csv(index=False, lineterminator="\n").encode("utf8"))
    table = pd.read_csv(OUT/"queue.csv", dtype={"code": str}).set_index("code")
    page = render_page(plan, table, "12月31日", "30日收盘424份核验通过。30日十点缺600660五分钟，触发情况未知。")
    save_once(OUT/"plan.json", encode(plan))
    (OUT/"20261231_watch.html").write_text(page, encoding="utf8")
    print("verified at", c.now().isoformat(), digest(encode(plan)), "max volume gap", coverage.volume_gap.max())
    for side in c.SIDES:
        print(side, len(plan[side]), plan[side][:10], plan[side+"_previous"][:5])
        print("added", sorted(set(plan[side][:10])-set(old[side][:10])),
              "left", sorted(set(old[side][:10])-set(plan[side][:10])))
    print(plan["previous_close"], plan["dip_ratio"], plan["jump_ratio"], plan["dip_max"], plan["jump_min"])


if __name__ == "__main__":
    run()
