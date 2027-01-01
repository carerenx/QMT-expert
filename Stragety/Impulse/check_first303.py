# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_first303.py。V303.md。核对原105空仓首批五股各申请一手的最低分位。
# 只读本机分钟和12月31日封存资料，1月4日只作昨收假设。无账户、无实盘操作。
import csv
from hashlib import sha256
import subprocess
from types import ModuleType
import math
import json

import check_close298 as sealed
from capture300 import SESSION
from check_drill276 import inputs
from check_native302 import SOURCE
from smoke_first303 import ORIGINAL
from check_priority259 import SIDES, quotes, reason
from execution_review_core import folder, get
from first_budget_core import snapshot
from first_lot_core import allocate, native, requirements, why
from main_data import ROOT
from selection_core import assemble_pool, market_cache

OUT = ROOT/"v303"
CAPITALS = (10000, 30000, 50000, 100000)


def original():
    # Preserve the input to the historical comparison even after V302 is maintained in place.
    path = OUT/"prior302.txt"
    if not path.exists():
        raw = SOURCE.read_bytes().replace(b"\r\n", b"\n")
        if sha256(raw).hexdigest() != ORIGINAL:
            rel = SOURCE.relative_to(SOURCE.parents[2]).as_posix()
            raw = subprocess.check_output(["git", "show", "e20f1e301ab7d123f9216729158c37ba5c7debad:"+rel],
                                          cwd=SOURCE.parents[2])
        assert sha256(raw).hexdigest() == ORIGINAL
        path.write_bytes(raw)
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != ORIGINAL:
        raise ValueError("expected original V302")
    q = ModuleType("original302")
    exec(compile(raw, str(path), "exec"), q.__dict__)
    assert q.MODE == "PAPER"
    return q


def trial(modules, day, side, quotes, spec, cash):
    exact = allocate(spec, cash)
    paper = native(modules[0], day, side, quotes, cash)
    other = native(modules[1], day, side, quotes, cash)
    assert paper == other, (day, side, cash, paper, other)
    if cash == spec["total"]:
        code = why(spec, cash, paper[1]) if not all(paper[0].values()) else ""
    else:
        code = ""
    return exact, paper[0], code


def case(modules, day, side, data, category):
    spec = requirements(side, data)
    minimum = spec["total"]
    row = dict(day=day, side=side, category=category, names=" ".join(data), driver=spec["branch"],
               min_cents=minimum, cap_cents=spec["cap"], reserve_cents=spec["reserve"], equal_cents=spec["equal"],
               thin=" ".join(spec["thin"]), invalid=" ".join(spec["invalid"]),
               below="", at="", above="", missing="", cause="", fixed_diff="", fixed_qty="",
               cash10000="", cash30000="", cash50000="", cash100000="")
    if spec["invalid"]:
        return row
    fixed = []
    for money in CAPITALS:
        wanted, sizes, _ = trial(modules, day, side, data, spec, money*100)
        row["cash"+str(money)] = sum(bool(x) for x in sizes.values())
        if wanted != sizes:
            fixed.append(str(money))
        if money == 50000:
            row["fixed_qty"] = " ".join(str(sizes[c]) for c in data)
    row["fixed_diff"] = " ".join(fixed)
    for change, key in ((-1, "below"), (0, "at"), (1, "above")):
        wanted, sizes, explanation = trial(modules, day, side, data, spec, minimum+change)
        assert all(wanted.values()) == (not spec["thin"] and change >= 0), (row, wanted)
        row[key] = sum(bool(x) for x in sizes.values())
        if change == 0 and not all(sizes.values()):
            row["missing"] = " ".join(c for c in data if not sizes[c])
            row["cause"] = "volume" if spec["thin"] else explanation
    return row


def history(modules):
    q = modules[1]
    cached = market_cache(q.STOCKS, OUT)
    m = assemble_pool("original", q.STOCKS, *cached)
    assert list(m.codes) == q.CODES == modules[0].CODES and len(m.codes) == 106
    dates = m.days.strftime("%Y%m%d").tolist()
    assert len(dates) == 1437 and dates[0] == "20200901" and dates[-1] == "20260806"
    print("checked", len(m.codes), len(dates), dates[0], dates[-1], flush=True)
    prior = {c: list(zip(m.close[:, j].tolist(), m.reference[:, j].tolist(), m.amount.iloc[:, j].tolist()))
             for j, c in enumerate(m.codes)}
    source = get(ROOT/"v260", "original")
    truth = source[source.method.eq("original")].set_index(["day", "side"])
    log = get(folder("original", "strict", 2, 10), "minutes")
    assert len(truth) == 1680 and truth.index.is_unique
    assert len(log) == 1105 and log.day.iloc[0] == "2022-01-04" and log.day.iloc[-1] == "2026-07-28"
    old = None
    results = []
    fixtures = []
    for i, entry in enumerate(log.itertuples(), dates.index("20220104")):
        day = dates[i]
        assert day == entry.day.replace("-", "") and i >= 20
        bars = {c: prior[c][i-20:i] for c in q.CODES}
        ten = quotes(m, i, 30)
        carry = bool(old and old["left"])
        if not carry:
            plan = q.watch_plan(day, dates[i-20:i], bars, m.reference[i, 0], old)
        old = q.new_day(old, day, dates[i-20:i], bars, ten, {})
        assert old["mode"] == entry.mode and old["targets"] == entry.picks.split() and old["left"] == entry.left
        if carry:
            continue
        for side in SIDES:
            names = [c for c in plan[side] if reason(ten[c]) == "ok"][:5]
            assert names == truth.loc[(entry.day, side), "targets"].split()
            assert side != entry.mode or names == old["targets"]
            category = "signal" if side == entry.mode else "idle" if entry.mode == "cash" else "other"
            data = inputs(q, m, i, 39, names)
            check = inputs(modules[0], m, i, 39, names)
            assert all(all(data[c][k] == check[c][k] for k in ("ref", "volume", "close", "outside")) for c in names)
            row = case(modules, entry.day, side, data, category)
            ix = [m.codes.index(c) for c in names]
            test = snapshot(m.bars[i, 39, ix], m.reference[i, ix], .5 if side == "dip" else 1., 50000)
            assert math.isclose(test[0]["bound"], float(requirements(side, data)["bound"]), abs_tol=1e-7, rel_tol=0.)
            if not row["invalid"] and not row["thin"]:
                amount = row["min_cents"]
                limits = [amount-1, amount, amount+1]+[x*100 for x in CAPITALS]
                spec = requirements(side, data)
                raw = {c: dict(ref=float(v["ref"]), close=float(v["close"]), volume=int(v["volume"]))
                       for c, v in data.items()}
                fixtures.append(dict(day=entry.day, side=side, data=raw, driver=spec["branch"], limits=limits,
                                     expected=[allocate(spec, x) for x in limits], category=category))
            results.append(row)
    assert len(results) == 1680 and sum(x["category"] == "signal" for x in results) == 47
    raw = json.dumps(fixtures, ensure_ascii=True, allow_nan=False).encode()
    target = OUT/"first.json"
    if target.exists():
        assert target.read_bytes() == raw
    else:
        target.write_bytes(raw)
    return results


def previous(modules):
    archive = sealed.windows(*sealed.c.inputs())
    ten = archive[0]["morning"]
    sample = archive[0]["first"]["values"]
    plan = SESSION.inputs()
    rows = []
    for side in SIDES:
        names = ten[1]["groups"][side][:5]
        data = {c: dict(ref=float(sample[c]["reference"]), volume=sample[c]["volume"],
                        close=float(sample[c]["close"])) for c in names}
        previous = case(modules, sealed.c.DAY, side, data, "observed_idle")
        evidence = archive[1]["first"][side]["evidence"]
        assert previous["fixed_qty"] == " ".join(str(evidence[c]["shares"]) for c in names)
        rows.append(previous)
        selected = plan[0][side+"_previous"][:5]
        for high in (False, True):
            items = {c: dict(ref=float(plan[1][c]), close=float(plan[1][c])*(1.10 if high else 1),
                             volume=10000) for c in selected}
            label = "limit_assumption" if high else "close_assumption"
            row = case(modules, SESSION.day, side, items, label)
            if high:
                assert row["min_cents"] == requirements(side, items, True)["total"]
            rows.append(row)
    return rows


def save(name, rows):
    with (OUT/(name+".csv")).open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True)
    modules = (original(), sealed.c.model())
    results = history(modules)
    save("cases", results)
    print("historical", len(results), flush=True)
    save("examples", previous(modules))
