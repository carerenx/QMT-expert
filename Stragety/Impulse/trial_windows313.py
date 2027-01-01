# -*- coding: utf-8 -*-
# python Stragety/Impulse/trial_windows313.py。V313.md。可加 --timing-only 仅复核每天首次确认日期。
# 逐个历史起点跑V312等待阶段，同一开轮日复用V312同额结清路径。1分钟本地缓存，不读账户。
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from zipfile import ZipFile

from bundle_round312 import SOURCE, DIGEST
from check_native302 import Terminal, markets, read
from check_round312 import play, unpack
from main_data import ROOT


OUT = ROOT/"v313"
HORIZONS = (5, 10, 20, 40, 60)
AMOUNTS = (3000000, 5000000)


def write(key, rows):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT/(key+".csv")
    with path.open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def prepare():
    material = markets()
    source = SOURCE.read_text(encoding="utf8")
    assert sha256(source.encode()).hexdigest() == DIGEST
    q = ModuleType("v312")
    exec(compile(source, SOURCE.name, "exec"), q.__dict__)
    assert q.MODE == "PAPER"
    calendar = read("V301_starts.csv")
    timeline = []
    with TemporaryDirectory() as tmp, ZipFile(ROOT/"v302"/"20220104_original.zip") as archive:
        desk = Terminal(*material, tmp)
        assert len(calendar) == len(archive.namelist()) == 1105
        assert [r["start"] for r in calendar] == [d for d in desk.dates if "20220104" <= d <= "20260728"]
        for r in calendar:
            day = r["start"]
            i = desk.dates.index(day)
            s = json.loads(archive.read(day+".json"))
            dates = s["dates"]
            assert dates == desk.dates[i-20:i] and day == s["day"] and s["done"] and not s["halt"]
            recent = dates[-11:]
            frame = desk.fund.loc[recent[0]+"093000":recent[-1]+"150000"]
            info = q.reduce_prior(frame, recent)
            assert info["status"] == "ok"
            info["day"] = day
            bounds = q.daily_bounds(desk.daily_frames["510300"].iloc[i-11:i])
            # During the wait there are no old positions, actions or previous holding days.
            # Score once per day. Each launch runs its own clock from its own available history.
            candidate = q.new_day(None, day, dates, s["prior"], s["snapshot"], {})
            candidate.update(dates=dates, prior=s["prior"], cash=50000., locks={}, due={})
            assert candidate["mode"] == s["clock"]["potential"]
            timeline.append((candidate, bounds, info))
    return q, calendar, timeline, material


def timing(q, calendar, timeline):
    rows = []
    for i, r in enumerate(calendar):
        for kind in ("full", "daily"):
            old = None
            current = dict(start=r["start"], history=kind, first="", mode="", names="", wait="", skipped=0)
            q._RUNTIME["clock_input"] = timeline[i][2] if kind == "full" else {}
            for j in range(i, len(timeline)):
                item = timeline[j]
                s = item[0].copy()
                c = q.decision_clock(old, s, s["dates"], s["prior"], item[1])
                assert not c["revision"]
                if j == i:
                    assert c["before"] == list(map(int, r[kind+"_states"].split()))
                s["clock"] = c
                q.apply_round(s, old)
                if c["qualified"]:
                    assert s["phase"] == "hold" and c["before"] == [0] and c["first"] == s["day"]
                    current.update(first=s["day"], mode=s["mode"], names=" ".join(s["targets"]), wait=j-i)
                    break
                assert not s["targets"] and s["phase"] == "wait" and not q.active(s)
                current["skipped"] += int(c["potential"] != "cash")
                old = s
            assert current["first"] == r[kind+"_first"]
            rows.append(current)
        if (i+1) % 250 == 0:
            print("starts", i+1, flush=True)
    return rows


def elapsed(day, index, r, actual):
    begin = index[day]
    if not r["first"]:
        return dict(first="", hold="", total="", exit_days="", end="")
    assert actual["names"] == r["names"] and actual["mode"] == r["mode"]
    enter = index[r["first"]]
    last = index[actual["end"]]
    hold = 12 if r["mode"] == "dip" else 3
    assert enter-begin == r["wait"] and last-enter+1 == int(actual["days"])-int(actual["wait"])
    assert last >= enter+hold
    return dict(first=enter-begin+1, hold=hold, total=last-begin+1,
                exit_days=last-enter+1-hold, end=actual["end"])


def status(r, horizon):
    if not r["first"] or r["first"] > horizon:
        return "waiting"
    if r["total"] <= horizon:
        return "settled"
    if r["first"]+r["hold"] > horizon:
        return "holding"
    return "exiting"


def additional(material, calendar):
    cases = {(r["start"], round(float(r["cash"])*100)): r for r in read("V310_paths.csv")}
    extra = []
    prior = next(r for r in calendar if r["start"] == "20241021")
    assert prior["daily_first"] == "20241106"
    with TemporaryDirectory() as tmp:
        roots = {c: unpack(Path(tmp).resolve(), c) for c in AMOUNTS}
        for c in AMOUNTS:
            extra.append(play(material, roots, c, prior["start"], "daily", prior, cases))
    return extra


def summarize(calendar, rows, actuals, extra):
    days = [r["start"] for r in calendar]
    index = {d: i for i, d in enumerate(days)}
    completed = {(r["first"], int(r["cents"])): r for r in actuals
                 if r["history"] == "full" and r["start"] == r["first"] and int(r["cents"]) in AMOUNTS}
    assert len(completed) == 82
    for row in extra:
        key = (row["first"], int(row["cents"]))
        assert key not in completed
        completed[key] = row
    assert len(completed) == 84
    launches = {}
    entries = []
    for r in rows:
        day = r["start"]
        key = (day, r["history"])
        for cents in AMOUNTS:
            settled = completed[r["first"], cents] if r["first"] else None
            result = elapsed(day, index, r, settled)
            launches[key, cents] = result
        entries.append(dict(start=day, history=r["history"], first=r["first"], mode=r["mode"], wait=r["wait"],
                            skipped=r["skipped"], end3=launches[key, AMOUNTS[0]]["end"],
                            end5=launches[key, AMOUNTS[1]]["end"], days3=launches[key, AMOUNTS[0]]["total"],
                            days5=launches[key, AMOUNTS[1]]["total"], observed=len(days)-index[day]))
    stats = []
    for h in HORIZONS:
        eligible = days[:len(days)-h+1]
        years = ["all"]+sorted({d[:4] for d in eligible}) if h in (20, 40) else ["all"]
        for year in years:
            selected = [d for d in eligible if year == "all" or d[:4] == year]
            for cents in AMOUNTS:
                stages = {}
                for kind in ("full", "daily"):
                    labels = [status(launches[(d, kind), cents], h) for d in selected]
                    stages[kind] = labels
                for kind, labels in stages.items():
                    other = stages["daily" if kind == "full" else "full"]
                    better = sum(x == "settled" and y != "settled" for x, y in zip(labels, other, strict=True))
                    stats.append(dict(horizon=h, year=year, cents=cents, history=kind, starts=len(labels),
                                      waiting=labels.count("waiting"), holding=labels.count("holding"),
                                      exiting=labels.count("exiting"), settled=labels.count("settled"),
                                      only_here=better))
    unique = []
    for first in sorted(set(r["first"] for r in rows if r["first"])):
        rec = completed[first, AMOUNTS[0]]
        other = completed[first, AMOUNTS[1]]
        summary = dict(first=first, mode=rec["mode"], days3=int(rec["days"])-int(rec["wait"]),
                       days5=int(other["days"])-int(other["wait"]))
        for kind in ("full", "daily"):
            used = [r for r in rows if r["history"] == kind and r["first"] == first]
            summary[kind] = len(used)
            summary[kind+"_earliest"] = used[0]["start"] if used else ""
            summary[kind+"_max_wait"] = max((r["wait"] for r in used), default="")
        unique.append(summary)
    return entries, stats, unique


def run(only):
    if not __debug__:
        raise RuntimeError("assertions required")
    prepared = prepare()
    rows = timing(*prepared[:3])
    print("timing verified", len(rows), "starts with confirmation", sum(bool(r["first"]) for r in rows))
    if only:
        write("timing", rows)
        return
    extra = additional(prepared[3], prepared[1])
    write("additional", extra)
    output = summarize(prepared[1], rows, read("V312_rounds.csv"), extra)
    for key, items in zip(("starts", "windows", "entries"), output, strict=True):
        write(key, items)
    print("linked", len(output[0]), "start conditions,", len(output[-1]), "distinct entries")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="V312单轮模拟观察天数复核")
    parser.add_argument("--timing-only", action="store_true")
    run(parser.parse_args().timing_only)
