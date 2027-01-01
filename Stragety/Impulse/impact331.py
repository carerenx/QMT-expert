# -*- coding: utf-8 -*-
# python Stragety/Impulse/impact331.py  V331.md。原105股，急跌12日第4日确认、急涨3日。
# 从原账到替换参考价再到单独送股税预留，逐笔复算首轮及连续账户。仅离线诊断。
from hashlib import sha256
import json

import check_continuous315 as continuous_check
import check_stress314 as round_check
import continuous315 as continuous
from paired_pool307 import rank, read
from reference331 import BONUS, STOCK, materials, save
from replay318 import Portfolio
import stress_round314 as single


def digest(obj):
    packed = json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return sha256(packed.encode()).hexdigest()


def signatures(tape):
    orders = []
    fills = []
    for s in tape:
        for key, o in sorted(s["orders"].items()):
            orders.append((key, o["side"], o["qty"], o["limit"], o["closed"]))
            if o["deals"]:
                fills.append((key, o["side"], o["deals"]))
    return digest(orders), digest(fills)


def ranks(markets, maps):
    before = markets["old"]
    after = markets["ref"]
    rows = []
    assert maps["net"] == maps["ref"]
    for i, (mode, picks) in maps["old"].items():
        assert mode == maps["ref"][i][0]
        if mode == "cash":
            continue
        first = rank(before, i)[1]
        second = rank(after, i)[1]
        changes = set(first)^set(second)
        moved = [c for k, c in enumerate(first) if c not in second or second.index(c) != k]
        rows.append(dict(day=before.days[i].strftime("%Y%m%d"), mode=mode, eligible=len(first),
                         new_eligible=len(second), changed_set=" ".join(sorted(changes)),
                         changed_rank=len(moved), original=" ".join(picks), actual=" ".join(second[:5]),
                         changed_five=int(first[:5] != second[:5])))
    return rows


def checked(row, expected):
    assert row.keys() == expected.keys()
    for k, v in row.items():
        assert str(v) == expected[k], (k, v, expected[k])


def evidence(arm, r, tape, counts, events):
    first = "mode" in r
    n = 0
    actions = 0
    kind = "single" if first else "continuous"
    for s in tape:
        for code, item in s["actions"].items():
            actions += 1
            if s["day"] == BONUS and code == STOCK:
                n += item[0]
                assert item[2]*10 == item[0]*3 and item[3] == "20220819"
                assert abs(item[4]-item[0]*(.02 if arm == "net" else .08)) < .00001
            events.append(dict(kind=kind, start=r["start"], cash=r["cash"], scenario=r["scenario"],
                               variant=arm, day=s["day"], code=code, shares=item[0], added=item[2],
                               available=item[3], due=round(item[4], 6), scheduled=item[5]))
    assert actions == counts["actions"]
    hashes = signatures(tape)
    return dict(kind=kind, start=r["start"], mode=r.get("mode", "both"), cash=r["cash"],
                scenario=r["scenario"], variant=arm, days=len(tape), actions=actions, bonus_base=n,
                orders=counts["orders"], fills=counts["fills"], order_hash=hashes[0], fill_hash=hashes[1],
                net=r["net"] if first else round(r["final"]-r["cash"], 6), dd=r["dd"])


def compare(rows):
    groups = {}
    for row in rows:
        key = tuple(row[k] for k in ("kind", "start", "mode", "cash", "scenario"))
        variants = groups.setdefault(key, {})
        assert row["variant"] not in variants
        variants[row["variant"]] = row
    changes = []
    for arms in groups.values():
        old = arms["old"]
        actual = arms["ref"]
        net = arms["net"]
        result = {k: old[k] for k in ("kind", "start", "mode", "cash", "scenario")}
        for k in ("days", "orders", "fills", "actions", "bonus_base"):
            result[k] = net[k]
        for label, a, b in (("ref", old, actual), ("bonus", actual, net)):
            result[label+"_orders_changed"] = int(a["order_hash"] != b["order_hash"])
            result[label+"_fills_changed"] = int(a["fill_hash"] != b["fill_hash"])
            result[label+"_delta"] = round(b["net"]-a["net"], 6)
        if not result["bonus_fills_changed"] and net["bonus_base"] == actual["bonus_base"]:
            assert abs(result["bonus_delta"]+.06*net["bonus_base"]) < .00001
        result.update(old_net=old["net"], new_net=net["net"], old_dd=old["dd"], new_dd=net["dd"])
        changes.append(result)
    return changes


def trace(before, after, capital, scenario):
    rows = []
    direct = 0.
    for left, right in zip(before, after, strict=True):
        assert left["day"] == right["day"] and left["targets"] == right["targets"]
        direct += sum(r[4] for r in right["actions"].values())-sum(r[4] for r in left["actions"].values())
        for key in sorted(set(left["orders"]) | set(right["orders"])):
            a = left["orders"].get(key, {})
            b = right["orders"].get(key, {})
            if a == b:
                continue
            order = a or b
            flow = order["side"]*(a.get("gross", 0)-b.get("gross", 0))+a.get("fees", 0)-b.get("fees", 0)
            rows.append(dict(cash=capital, scenario=scenario, day=left["day"], code=order["code"],
                             minute=order["start"], side=order["side"], limit=order["limit"],
                             old_requested=a.get("qty", 0), new_requested=b.get("qty", 0),
                             old_fill=a.get("filled", 0), new_fill=b.get("filled", 0),
                             old_open=round(left["initial"], 6), new_open=round(right["initial"], 6),
                             flow_delta=round(flow, 8), end_nav_delta=round(right["nav"]-left["nav"], 6)))
    assert abs(sum(r["flow_delta"] for r in rows)+direct-after[-1]["cash"]+before[-1]["cash"]) < .00001
    return rows


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    markets, marks = materials()
    maps = {label: continuous.prepare(Portfolio(m)) for label, m in markets.items()}
    ranking = ranks(markets, maps)
    save("ranks", ranking)
    print("triggers", len(ranking), "five changed", sum(r["changed_five"] for r in ranking), flush=True)
    baseline = {(r["start"], int(r["cash"]), r["scenario"]): r for r in read("V314_paths.csv")}
    original = {(int(r["cash"]), r["scenario"]): r for r in read("V315_summary.csv") if r["arm"] == "both"}
    starts = sorted({r["first"] for r in read("V313_entries.csv") if int(r["full"])})
    assert len(starts) == 41 and len(baseline) == 656 and len(original) == 16
    snapshots = {}
    trades = []
    ledger = []
    events = []
    for arm, m in markets.items():
        desk = Portfolio(m)
        paths = []
        totals = []
        years = []
        for capital in (30000, 50000):
            for policy in single.PLAN:
                for start in starts:
                    signal = maps[arm][desk.days.index(start)]
                    case = dict(start=start, cents=capital*100, mode=signal[0], names=" ".join(signal[1]))
                    row, tape = single.replay(desk, marks, case, policy)
                    if arm == "old":
                        checked(row, baseline[start, capital, policy.name])
                    count = round_check.audit(tape, row, case, m, desk.days, desk.iso, desk.index)
                    ledger.append(evidence(arm, row, tape, count, events))
                    paths.append(row)
                tape = continuous.replay(desk, marks, maps[arm], capital, "both", policy)
                row, annual = continuous.metrics(desk, marks, (capital, policy.name, "both"), tape, len(tape)-1)
                if arm == "old":
                    checked(row, original[capital, policy.name])
                count = continuous_check.inspect(row, tape, desk, marks, maps[arm])
                ledger.append(evidence(arm, row, tape, count, events))
                if arm == "ref":
                    snapshots[capital, policy.name] = tape
                if arm == "net":
                    trades.extend(trace(snapshots.pop((capital, policy.name)), tape, capital, policy.name))
                totals.append(row)
                years.extend(annual)
        assert len(paths) == 656 and all(r["settled"] for r in paths)
        if arm == "net":
            save("summary", single.summarize(paths))
            save("continuous", totals)
            save("years", years)
        print("audited", arm, len(paths), len(totals), flush=True)
    assert len(ledger) == 2016
    assert not snapshots
    save("trades", trades)
    save("actions", events)
    save("hashes", ledger)
    delta = compare(ledger)
    assert len(delta) == 672
    save("effects", delta)


if __name__ == "__main__":
    run()
