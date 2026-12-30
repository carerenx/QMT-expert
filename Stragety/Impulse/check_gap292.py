# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_gap292.py。见V292.md。先按V289生成本机历史模拟日期文件。
# 历史逐一遮掉开轮日1或2只股票的十点行情，枚举资格；不改变观察日、策略或原模拟账本。
from hashlib import sha256
from itertools import combinations, product
from pathlib import Path
from zipfile import ZipFile
import csv
import json

from main_data import ROOT
from rank_gap292 import ETF, direction, inspect, possible, prefix, prepare, qualify
from selection_core import assemble_pool, market_cache


BASE = Path(__file__).resolve().parent
OUT = ROOT/"v292"
QUEUE = "191aee26641f046e9fd6dda908c3d2a67506f9015d29ba22f11f867095fd6cf9"


def read(name):
    with (BASE/name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write(name, rows):
    with (OUT/(name+".csv")).open("w", newline="", encoding="utf8") as f:
        table = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        table.writeheader()
        table.writerows(rows)


def queue():
    assert sha256((BASE/"V278_queue.csv").read_bytes().replace(b"\r\n", b"\n")).hexdigest() == QUEUE
    source = read("V278_queue.csv")
    assert len(source) == len({r["code"] for r in source}) == 105
    rows = []
    for side in ("dip", "jump"):
        ranks = sorted(source, key=lambda r: int(r[side]))
        observed = {}
        for rank, r in enumerate(ranks, 1):
            assert float(r["median_low"]) >= 1e8 and int(r[side]) == rank
            observed[r["code"]] = 3 < float(r["previous_close"]) < 90
        order = [r["code"] for r in ranks]
        targets = [c for c in order if observed[c]][:5]
        for r in ranks:
            c = r["code"]
            ref = float(r["previous_close"])
            seen = {k: v for k, v in observed.items() if k != c}
            no_ref = prefix(order, seen, {})
            with_ref = prefix(order, seen, {c: ref})
            assert not no_ref["unique_order"] or no_ref["unique_order"] == targets
            assert not with_ref["unique_order"] or with_ref["unique_order"] == targets
            rows.append(dict(day="20261231", basis="previous_close_scenario", side=side, rank=r[side],
                             code=c, original_name=r["original_name"], previous_close=ref,
                             in_five=int(c in targets), need_full=int(not no_ref["unique_order"]),
                             need_given_ref=int(not with_ref["unique_order"]),
                             possible_if_unchanged=int(possible(ref))))
    return rows


def enumerate_options(rank, top, missing, can_enter):
    # Exhaustive counterfactual completion. Only five observed survivors are needed.
    seen = tuple(c for c in top if c not in missing)[:5]
    choices = [c for c in missing if c in rank and c in can_enter]
    outcomes = set()
    for bits in product((0, 1), repeat=len(choices)):
        inserted = [c for c, keep in zip(choices, bits) if keep]
        outcomes.add(tuple(sorted(list(seen)+inserted, key=rank.get)[:5]))
    return seen, outcomes


def cases(s, plan, side, triggered, order, accepted, size, singles):
    symbols = plan["symbols"]
    passed = [c for c in order if accepted[c]]
    targets = tuple(passed[:5])
    assert len(targets) == 5
    rank = {c: j for j, c in enumerate(order, 1)}
    depth = rank[targets[-1]]
    if triggered:
        assert list(targets) == s["targets"]
    sample = s["snapshot"]
    refs = {c: sample[c]["ref"] for c in symbols}
    allowed = {c for c in symbols if refs[c] >= (3.-1e-10)/1.093 and refs[c] <= (90.+1e-10)/.907}
    assert set(passed) <= allowed
    outside = {c for c, q in sample.items() if q["outside"]}
    held = set(s["opening"])
    count = 0
    skip_error = 0
    fail = 0
    flag = 0
    missing_old = 0
    statistics = {}
    for name in ("absent", "ref"):
        for field in ("certain", "released", "old", "ambiguous_same"):
            statistics[name+"_"+field] = 0
    for removed in combinations(symbols, size):
        count += 1
        gaps = set(removed)
        visible = {c: status for c, status in accepted.items() if c not in gaps}
        flagged = bool(outside-gaps)
        flag += int(flagged)
        missing_held = bool(held & gaps)
        missing_old += int(missing_held)
        seen = tuple(c for c in passed if c not in gaps)[:5]
        wrong = seen != targets
        skip_error += int(wrong)
        if wrong and missing_held:
            fail += 1
        values = []
        for name, known, possible_codes in (("absent", {}, gaps), ("ref", {c: refs[c] for c in gaps}, allowed)):
            result = prefix(order, visible, known)
            found = tuple(result["unique_order"])
            options = enumerate_options(rank, passed[:5+size], gaps, possible_codes)
            assert options[0] == seen and targets in options[1]
            assert bool(found) == (len(options[1]) == 1 and len(seen) == 5)
            assert not found or found == targets
            if found:
                statistics[name+"_certain"] += 1
                if not flagged:
                    statistics[name+"_released"] += 1
                    statistics[name+"_old"] += int(missing_held)
            elif not wrong:
                statistics[name+"_ambiguous_same"] += 1
            values.append(bool(found))
        assert not values[0] or values[1]
        if triggered and size == 1 and (not values[0] or missing_held):
            c = removed[0]
            singles.append(dict(day=s["day"], side=side, code=c, rank=rank.get(c, ""), held=int(missing_held),
                                price=sample[c]["close"], ref=refs[c], selected=int(c in targets),
                                possible_if_ref=int(c in allowed), certain_absent=int(values[0]),
                                certain_ref=int(values[1]), outside_seen=int(flagged),
                                displaced=next((v for v in seen if v not in targets), "")))
    assert statistics["absent_certain"]+statistics["absent_ambiguous_same"]+skip_error == count
    assert statistics["ref_certain"]+statistics["ref_ambiguous_same"]+skip_error == count
    return dict(day=s["day"], side=side, triggered=int(triggered), hidden=size, cases=count,
                depth=depth, outside_seen=flag, missing_held=missing_old, wrong_if_skipped=skip_error,
                skipped_and_held=fail, targets=" ".join(targets), **statistics)


def inspect_flags(s, order, accepted):
    sample = s["snapshot"]
    target = s["targets"]
    flags = {c for c, q in sample.items() if q["outside"]}
    if not flags:
        return []
    visible = {c: observed for c, observed in accepted.items() if c not in flags}
    hidden = sorted(flags-{ETF})
    refs = {c: sample[c]["ref"] for c in hidden}
    masked = dict(s, snapshot={c: v for c, v in sample.items() if c not in flags}, known_outside=sorted(flags))
    if ETF not in flags:
        assert inspect(masked)["unique_order"] == []
    rank = {c: i for i, c in enumerate(order, 1)}
    eligible = [c for c in order if accepted[c]]
    no_ref = prefix(order, visible, {})
    has_ref = prefix(order, visible, refs)
    for info, candidates in ((no_ref, set(hidden)), (has_ref, {c for c in hidden if possible(refs[c])})):
        opts = enumerate_options(rank, eligible, set(hidden), candidates)
        assert tuple(target) in opts[1] and bool(info["unique_order"]) == (len(opts[1]) == 1)
    records = []
    for c in sorted(flags):
        q = sample[c]
        records.append(dict(day=s["day"], side=s["mode"], code=c, count=len(flags), rank=rank.get(c, ""),
                            held=int(c in s["opening"]), selected=int(c in target), fund=int(c == ETF),
                            low=q["low"], high=q["high"], mean=round(q["amount"]/q["volume"], 6),
                            same_if_unknown=int(ETF not in flags and no_ref["unique_order"] == target),
                            same_if_ref=int(ETF not in flags and has_ref["unique_order"] == target)))
    return records


def validate_market(s, m, i):
    assert s["day"] == m.days[i].strftime("%Y%m%d")
    assert s["dates"] == m.days[i-20:i].strftime("%Y%m%d").tolist()
    assert set(s["snapshot"]) == set(m.codes)
    for j, c in enumerate(m.codes):
        bar = m.bars[i, 30, j]
        seen = s["snapshot"][c]
        assert seen["close"] == bar[3] and seen["volume"] == bar[4] and seen["amount"] == bar[5]
        assert seen["ref"] == m.reference[i, j]
        if bar[4]:
            assert seen["high"] == bar[1] and seen["low"] == bar[2]
        a = s["prior"][c]
        assert [x[0] for x in a] == m.close[i-20:i, j].tolist()
        assert [x[1] for x in a] == m.reference[i-20:i, j].tolist()
        assert [x[2] for x in a] == m.amount.iloc[i-20:i, j].tolist()


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(parents=True, exist_ok=True)
    codes = sorted(r["code"] for r in read("original105.csv"))
    cached = market_cache(codes, OUT)
    assert len(cached[0]) == 106 and len(cached[1]) == 1437
    assert str(cached[1][0].date()) == "2020-09-01" and str(cached[1][-1].date()) == "2026-08-06"
    print("Verified", len(cached[0]), len(cached[1]), cached[1][0], cached[1][-1], flush=True)
    m = assemble_pool("original", codes, cached[0], cached[1])
    first = m.days.get_loc("2022-01-04")
    baseline = read("V288_sessions.csv")
    control = {r["day"].replace("-", ""): r for r in read("V259_rounds.csv") if r["method"] == "original"}
    assert len(baseline) == 1105 and len(control) == 47
    records = []
    singles = []
    flags = []
    carry = 0
    with ZipFile(ROOT/"v289"/"historical_only.zip") as archive:
        assert len(archive.namelist()) == 1105
        for i, row in enumerate(baseline, first):
            day = row["day"].replace("-", "")
            s = json.loads(archive.read(day+".json"))
            validate_market(s, m, i)
            assert s["mode"] == row["mode"] and s["left"] == int(row["left"]) and s["targets"] == row["picks"].split()
            skip = carry > 0
            carry = s["left"]
            if skip:
                continue
            plan = prepare(day, s["dates"], s["prior"])
            actual = direction(plan, s["snapshot"][ETF])
            assert actual == s["mode"] and (day in control) == (actual != "cash")
            eligible = {c: qualify(s["snapshot"][c]) for c in codes}
            for side in ("dip", "jump"):
                order = plan["order"][side]
                triggered = side == actual
                one = cases(s, plan, side, triggered, order, eligible, 1, singles)
                records.append(one)
                if triggered:
                    assert one["targets"] == control[day]["targets"] and one["depth"] == int(control[day]["depth"])
                    records.append(cases(s, plan, side, True, order, eligible, 2, singles))
                    flags.extend(inspect_flags(s, order, eligible))
                    report = inspect(s)
                    assert report["unique_order"] == ([] if report["outside"] else s["targets"])
            if len(records)//300 != (len(records)-2-int(day in control))//300:
                print("Checked groups", len(records), day, flush=True)
    assert len(records) == 1680+47 and sum(r["triggered"] for r in records) == 94
    write("groups", records)
    write("gaps", singles)
    write("flags", flags)
    write("priority", queue())
    for size in (1, 2):
        subset = [r for r in records if r["triggered"] and r["hidden"] == size]
        print(size, {k: sum(r[k] for r in subset) for k in ("cases", "wrong_if_skipped", "absent_certain",
                                                           "ref_certain", "absent_released", "ref_released")})


if __name__ == "__main__":
    run()
