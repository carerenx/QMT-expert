# -*- coding: utf-8 -*-
# python Stragety/Impulse/one_jump316.py。V316.md。本机分钟数据与V315连续账户逐日压缩文件。
# 只在一个急涨日反转是否买入，仍占三天，急跌优先12日且第4日确认。每次从原起点连续重算到结清。
import csv
import json
from zipfile import ZipFile, ZIP_DEFLATED

from check_continuous315 import inspect, signals as reference_signals
from check_native302 import model, read
from continuous315 import CAPITALS, OUT as SOURCE, PLAN, START, event_dates, inputs, metrics, prepare, replay
from main_data import ROOT


OUT = ROOT/"v316"


def write(name, items):
    with (OUT/(name+".csv")).open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, list(items[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(items)


def signed(treated, untreated):
    return round(treated["cash"]-untreated["cash"], 6)


def size(s):
    return {k: (o["qty"], o["side"]) for k, o in s["orders"].items()}


def compare(original, changed, idx, drop):
    assert original[:idx] == changed[:idx]
    treated = original if drop else changed
    untreated = changed if drop else original
    assert treated[idx]["event"] == "jump" and untreated[idx]["event"] == "skip"
    assert all(treated[i]["left"] == untreated[i]["left"] and
               treated[i]["event"] == untreated[i]["event"] for i in range(idx+1, len(original)))
    assert treated[-1]["clear"] and untreated[-1]["clear"]
    flat = next(i for i in range(idx+3, len(treated)) if treated[i]["clear"] and untreated[i]["clear"])
    before = signed(treated[flat], untreated[flat])
    final = signed(treated[-1], untreated[-1])
    later = [s["day"] for s, ref in zip(treated[flat+1:], untreated[flat+1:], strict=True) if size(s) != size(ref)]
    return dict(entry_cash=round(treated[idx]["initial"], 6), prior_positions=len(treated[idx]["opening"]),
                clear=treated[flat]["day"], at_clear=before, final_delta=final, sign_flip=int(before*final < 0),
                later=round(final-before, 6), size_days=len(later), first_diff=later[0] if later else "")


def classify(day, dates, old):
    if old[day]["qualified"] == "1":
        return "confirmed"
    return "roll" if day in dates else "uncertain"


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    materials = inputs()
    desk = materials[0]
    prepared = prepare(desk)
    decisions = reference_signals(model(), desk.days, desk.days.index(START), len(prepared))
    print("checked 106 x 1437 x 241, dates", len(decisions), flush=True)
    old = {r["start"]: r for r in read("V306_rounds.csv")}
    dates = {r["expected"] for r in old.values() if r["obstacle"] == "next"}
    assert len(dates) == 5
    results = []
    pairs = []
    OUT.mkdir(parents=True, exist_ok=True)
    with ZipFile(SOURCE/"states.zip") as archive, ZipFile(OUT/"states.zip", "w", compression=ZIP_DEFLATED) as out:
        for capital in CAPITALS:
            for policy in (PLAN[0], PLAN[-1]):
                label = f"{capital}_{policy.name}_"
                a = json.loads(archive.read(label+"both.json"))
                b = json.loads(archive.read(label+"wait.json"))
                dates_a = event_dates(a, "jump")
                assert len(dates_a) == 28 and dates_a == event_dates(b, "skip")
                before = signed(a[-1], b[-1])
                for day in dates_a:
                    idx = desk.days.index(day)-desk.days.index(START)
                    group = classify(day, dates, old)
                    pair = dict(cash=capital, scenario=policy.name, day=day, group=group, all_minus_none=before)
                    for drop in (True, False):
                        arm = "both" if drop else "wait"
                        choice = "wait" if drop else "both"
                        original = a if drop else b
                        tape = replay(*materials, prepared, capital, arm, policy, override={day: choice})
                        impact = compare(original, tape, idx, drop)
                        path = metrics(*materials, (capital, policy.name, arm), tape, len(tape)-1)[0]
                        path["reverse_jump"] = day
                        assert path["dips"] == 19 and path["jumps"] == (27 if drop else 1)
                        checked = inspect(path, tape, *materials, decisions)
                        name = "drop" if drop else "only"
                        out.writestr(label+day+"_"+name+".json", json.dumps(tape, sort_keys=True, allow_nan=False))
                        results.append(dict(cash=capital, scenario=policy.name, day=day, group=group, trial=name,
                                            **impact, final=path["final"], dd=path["dd"], fees=path["fees"],
                                            orders=checked["orders"], fills=checked["fills"], actions=checked["actions"]))
                        pair[name] = impact["final_delta"]
                        pair[name+"_clear"] = impact["at_clear"]
                        if drop:
                            pair["after_minus_none"] = signed(tape[-1], b[-1])
                            pair["reversed"] = int(pair["after_minus_none"]*before < 0)
                    pair["different_sign"] = int(pair["drop"]*pair["only"] < 0)
                    pairs.append(pair)
                print(capital, policy.name, len(results), flush=True)
    write("paths", results)
    write("pairs", pairs)


if __name__ == "__main__":
    run()
