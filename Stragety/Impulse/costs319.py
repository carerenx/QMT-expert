# -*- coding: utf-8 -*-
# python Stragety/Impulse/costs319.py  仅离线，先按V318.md准备行情。见V319.md。
# 重放原105两档41个首轮及8种撮合。实际模拟股数、日期固定，仅逐笔拆解价格变化和费用。
import csv
from decimal import Decimal as D
from statistics import mean
from statistics import median

from check_stress314 import audit
from inputs318 import HERE
from inputs318 import PACK
from inputs318 import load
from inputs318 import require
from main_data import ROOT
from replay318 import Portfolio
from stress_round314 import PLAN
from stress_round314 import replay


OUT = ROOT / "v319"
FIELDS = ("ten", "to_request", "to_fill", "range_cost", "gross", "commission", "stamp", "extra", "net")


def read(filename):
    with (HERE / filename).open(encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def write(name, rows):
    with (OUT / (name + ".csv")).open("w", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def value(v):
    return D(str(v))


def decompose(order, bars, tax, policy):
    side = order["side"]
    start = order["start"]
    assert side in (-1, 1) and 30 <= start-2
    mark = value(bars[30, 3])
    request = value(bars[start-2, 3])
    result = {k: D(0) for k in FIELDS}
    turnover = D(0)
    charges = D(0)
    filled = 0
    for label, deal in order["deals"].items():
        t = int(label)
        qty = int(deal[0])
        paid = value(deal[1])
        close = value(bars[t, 3])
        assert qty == deal[0] and qty > 0 and start <= t <= start+10
        assert bars[t, 4] > 0 and paid == value(bars[t, 1 if side == 1 else 2])
        signed = -side*qty
        result["ten"] += signed*mark
        result["to_request"] += signed*(request-mark)
        result["to_fill"] += signed*(close-request)
        result["range_cost"] += signed*(paid-close)
        turnover += paid*qty
        charges += value(deal[2])
        filled += qty
    assert filled == order["filled"] and abs(turnover-value(order["gross"])) < D(".000001")
    result["gross"] = -side*turnover
    if turnover:
        result["commission"] = -max(D(policy.minimum), turnover*D(".0003"))
        result["extra"] = -value(policy.extra)*turnover
        result["stamp"] = -value(tax)*turnover if side < 0 else D(0)
    fees = result["commission"] + result["extra"] + result["stamp"]
    assert abs(fees+charges) < D(".000001") and abs(fees+value(order["fees"])) < D(".000001")
    result["net"] = result["gross"]+fees
    assert result["range_cost"] <= 0 and sum(result[k] for k in FIELDS[:4]) == result["gross"]
    return result


def account(desk, tape, row, policy):
    totals = {k: D(0) for k in FIELDS}
    buys = D(0)
    sales = D(0)
    empty = 0
    dividends = D(0)
    for state in tape:
        i = desk.days.index(state["day"])
        dividends += sum(value(action[4]) for action in state["actions"].values())
        for order in state["orders"].values():
            j = desk.index[order["code"]]
            bars = desk.m.bars[i, :, j]
            if bars[30, 4] == 0:
                empty += len(order["deals"])
            changes = decompose(order, bars, desk.m.sell_tax[i], policy)
            if order['side'] == 1:
                buys += changes['to_request']
            else:
                sales += changes['to_request']
            for key in totals:
                totals[key] += changes[key]
    for key in ("ten", "gross", "net"):
        totals[key] += dividends
    assert row["settled"] == 1 and not tape[-1]["positions"] and not tape[-1]["due"]
    assert sum(totals[k] for k in FIELDS[:4]) == totals["gross"]
    assert totals["gross"] + sum(totals[k] for k in FIELDS[5:8]) == totals["net"]
    assert abs(totals["gross"]-totals["net"]-value(row["fees"])) < D(".000001")
    assert abs(totals["net"]-value(row["net"])) < D(".000001")
    assert buys+sales == totals["to_request"]
    return dict(buy_gap=buys, sell_gap=sales, start=row["start"], cash=row["cash"], scenario=row["scenario"], mode=row["mode"],
                fills=row["fills"], no_fill=row["no_fill"], zero_ten=empty, dividend=dividends, **totals)


def summarize(rows):
    for cash in (30000, 50000):
        for policy in PLAN:
            for mode in ("dip", "jump"):
                for period in ("all", "early", "late"):
                    selected = [r for r in rows if r["cash"] == cash and r["scenario"] == policy.name
                                and r["mode"] == mode and period in
                                ("all", "early" if r["start"] < "20240101" else "late")]
                    scale = D(100)/cash
                    gross = sorted(r["gross"] for r in selected)
                    net = sorted(r["net"] for r in selected)
                    assert len(net) > 1 and all(a >= b for a, b in zip(gross, net, strict=True))
                    values = {k: mean(r[k] for r in selected)*scale for k in FIELDS}
                    for key in ("buy_gap", "sell_gap", "to_request"):
                        gaps = sorted(r[key] for r in selected)
                        values[key] = mean(gaps)*scale
                        values["median_"+key] = median(gaps)*scale
                        values["omit_worst_"+key] = mean(gaps[1:])*scale
                    values["trim_gross"] = mean(gross[:-1])*scale
                    values["trim_net"] = mean(net[:-1])*scale
                    yield dict(cash=cash, scenario=policy.name, mode=mode, period=period,
                               rounds=len(selected), fills=sum(r["fills"] for r in selected),
                               no_fill=sum(r["no_fill"] for r in selected), zero_ten=sum(r["zero_ten"] for r in selected),
                               gross_wins=sum(v > 0 for v in gross), wins=sum(v > 0 for v in net),
                               turned=sum(r["gross"] > 0 >= r["net"] for r in selected),
                               **{k: round(v, 8) for k, v in values.items()})


def run():
    require(__debug__, "禁止关闭断言")
    material = load(PACK)
    desk = Portfolio(material[0])
    baseline = [r for r in read("V312_rounds.csv") if r["history"] == "full" and r["start"] == r["first"]
                and r["cents"] in ("3000000", "5000000")]
    assert len(baseline) == 82 and len({r["first"] for r in baseline}) == 41
    rows = []
    replayed = {}
    for case in baseline:
        for policy in PLAN:
            output = replay(desk, material[2], case, policy)
            row = output[0]
            tape = output[1]
            audit(tape, row, case, desk.m, desk.days, desk.iso, desk.index)
            rows.append(account(desk, tape, row, policy))
            key = (row["start"], str(row["cash"]), policy.name)
            assert key not in replayed
            replayed[key] = {k: str(v) for k, v in row.items()}
    assert len(replayed) == 656
    for ref in read("V314_paths.csv"):
        row = replayed.pop((ref["start"], ref["cash"], ref["scenario"]))
        assert row == ref, (ref["start"], [(k, row[k], ref[k]) for k in row if row[k] != ref[k]])
    assert not replayed
    summary = list(summarize(rows))
    assert len(summary) == 96
    OUT.mkdir(exist_ok=True, parents=True)
    write("paths", rows)
    write("costs", summary)
    print("Verified", len(rows), "paths", sum(r["fills"] for r in rows), "fills",
          sum(r["no_fill"] for r in rows), "unfilled", sum(r["zero_ten"] for r in rows), "no-volume marks")


if __name__ == "__main__":
    run()
