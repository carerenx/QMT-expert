# -*- coding: utf-8 -*-
# python Stragety/Impulse/trial_cash310.py --cash 30000.00 [--details]。历史研究复现用 --study，见V310.md。
# 原105首轮独立模拟，急跌半预算12日、第4日确认后追加，急涨3日。到期只卖，1%容量、整手与权益。
# 仅用研究机本地历史，重算申请、逐分钟持股和结清，不接账户，不改V302。
import argparse
import csv
from decimal import Decimal
from pathlib import Path
import re
from statistics import mean, median
from tempfile import TemporaryDirectory

import numpy as np

from check_native302 import model
from paired_pool307 import Study, confirm, purchase, quote, rank, read
from refill_risk308 import intraday, stamp
from selection_core import assemble_pool, market_cache
from single_exit306 import ROOT, liquidate, mark, rounded


OUT = ROOT/"v310"
SIZES = (10000, 30000, 50000, 100000)


def parse_funds(text):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", text):
        raise argparse.ArgumentTypeError("请用元输入正数，最多两位小数")
    if Decimal(text) >= Decimal(2**46):
        raise argparse.ArgumentTypeError("金额过大，无法按分试算")
    cents = int(Decimal(text)*100)
    if cents <= 0 or round((cents/100)*100) != cents:
        raise argparse.ArgumentTypeError("金额须为正且本模拟能区分到分")
    return cents


def market(native):
    marks = {}
    with TemporaryDirectory() as temp:
        result = market_cache(native.STOCKS, Path(temp), marks=marks)
    cache = result[0]
    days = result[1]
    assert set(cache) == set(marks) == set(native.STOCKS) | {"510300"}
    assert len(cache) == 106 and str(days[0].date()) == "2020-09-01" and str(days[-1].date()) == "2026-08-06"
    for c, item in marks.items():
        assert item["price"].shape == item["traded"].shape == (1437, 241)
        assert np.array_equal(item["price"][:, -1], cache[c]["close"])
        assert np.array_equal(item["price"][:, :115], cache[c]["bars"][:, :, 3])
    return Study(assemble_pool("original", native.STOCKS, cache, days)), marks


def risk(principal, days, grids):
    assert len(days) == len(grids) and all(len(x) == 241 for x in grids)
    # Only the drawdown grid is normalized. Equal values use the earliest time.
    values = np.round(np.concatenate(([principal], *grids)), 8)
    peak = np.maximum.accumulate(values)
    losses = (values/peak-1)*100
    low = int(losses.argmin())
    high = int(values[:low+1].argmax())
    def at(n):
        return stamp(days[(n-1)//241], (n-1) % 241) if n else "start"
    return dict(dd=float(losses[low]), peak=at(high), trough=at(low),
                peak_loss=float(peak[low]-values[low]), min_nav=float(values.min()))


def native_first(native, desk, i, names, mode, capital):
    rows = {}
    m = desk.m
    for c in names:
        j = desk.index[c]
        rows[c] = quote(m.bars[i, 39, j], float(m.reference[i, j]))
    state = dict(day=desk.days[i], targets=names, opening={}, orders={}, positions={}, exhausted=[],
                 last=40, halt="", exposure=.5 if mode == "dip" else 1., refill=False, budget=None,
                 refs={c: q["ref"] for c, q in rows.items()})
    batch = native.propose(state, 41, rows, capital, {})
    return {x["code"]: x["qty"] for x in batch}


def ordered(names, positions):
    return " ".join(str(positions.get(c, 0)) for c in names)


def simulate(native, desk, marks, event, names, kind, cents, states=None):
    start = event["start"]
    mode = event["mode"]
    capital = cents/100
    first = desk.days.index(start)
    length = 12 if mode == "dip" else 3
    assert desk.days[first+length] == event["expected"]
    state = dict(cash=capital, positions={}, due={}, locks={})
    batch = native_first(native, desk, first, names, mode, capital)
    grids = []
    records = []
    counts = []
    confirmed = False
    for i in range(first, desk.days.index("20260728")+1):
        desk.current = i
        t = i-first
        entry = desk.open(i, state)
        if t < length:
            if t == 3:
                confirmed = confirm(desk.m, i)
            entry[0].update(targets=names, mode=mode, refill=t == 3 and confirmed,
                            exposure=.5 if mode == "dip" and not confirmed else 1.)
            state = purchase(desk.m, i, desk.index, *entry)
            counts.append(len(state["positions"]))
            holding = ordered(names, state["positions"])
            if not t:
                issued = {o["code"]: o["qty"] for o in state["orders"].values() if o["start"] == 41}
                assert issued == batch, (start, kind, "首批数量不符", batch, issued)
                bought = holding
        else:
            state = liquidate(desk.m, i, desk.index, *entry)
        r = mark(desk.m, i, desk.index, state, start, "hold" if t < length else "exit")
        if cents == 5000000 and kind in ("fixed", "input"):
            desk.check(state, r)
        grids.append(intraday(state, marks, i, r))
        records.append(r)
        if states is not None:
            states.append(state)
        if t >= length and not state["positions"] and not state["due"]:
            break
    if state["positions"] or state["due"] or state["locks"]:
        raise ValueError("截止日未结清")
    balances = [r["day"] for r in records]
    cash = state["cash"]
    profit = cash-capital
    fees = sum(r["fees"] for r in records)
    assert abs(sum(r["sell"]-r["buy"]+r["dividend"] for r in records)-fees-profit) < 1e-5
    if cents == 5000000:
        assert abs(profit-float(event["profit"])) < 1e-5 and balances[-1] == event["settled"]
    ref_pct = float(event["profit"])/500
    pct = profit/capital*100
    flat = next(i for i in range(length, len(records)) if not records[i]["stocks"])
    assert len(counts) == length
    return rounded(dict(start=start, mode=mode, qualified=int(event["qualified"]), kind=kind, cash=capital,
                        names=" ".join(names), request=ordered(names, batch), first_qty=bought,
                        final_qty=holding, requested=len(batch), first=counts[0], last=counts[-1],
                        ever=int(max(counts) > 0), full=int(max(counts) == 5), missed=sum(5-x for x in counts),
                        signals=int(confirmed), bought4=records[3]["buy"] if length == 12 else 0.,
                        first_spent=records[0]["buy"]+records[0]["fees"],
                        end=balances[-1], extra=len(records)-1-length, flat_extra=flat-length, fees=fees,
                        final_cash=cash, net=profit, pct=pct, vs_scaled=profit-ref_pct*capital/100,
                        flipped=int(profit*ref_pct < 0), **risk(capital, balances, grids)))


def alternatives(ref, custom):
    if custom is not None:
        return [("input", custom)]
    boundary = int(ref["min_cents"])
    assert boundary > 1
    return [("fixed", v*100) for v in SIZES]+[("below", boundary-1), ("at", boundary)]


def run_paths(custom=None):
    native = model()
    data = market(native)
    desk = data[0]
    references = {r["day"].replace("-", ""): r for r in read("V303_cases.csv") if r["category"] == "signal"}
    events = read("V306_rounds.csv")
    assert len(events) == len(references) == 47
    rows = []
    errors = []
    for event in events:
        day = event["start"]
        ref = references[day]
        selection = rank(desk.m, desk.days.index(day))
        names = selection[1][:5]
        assert selection[0] == ref["side"] == event["mode"] and names == ref["names"].split()
        for kind, cents in alternatives(ref, custom):
            desk.current = desk.days.index(day)
            try:
                row = simulate(native, desk, data[1], event, names, kind, cents)
            except ValueError as exc:
                if not str(exc).startswith(("申请用量额不符 ", "截止日未结清")):
                    raise
                errors.append(dict(start=day, mode=event["mode"], qualified=int(event["qualified"]),
                                   day=desk.days[desk.current], kind=kind, cash=cents/100, error=str(exc)))
                continue
            if kind == "fixed":
                assert row["requested"] == int(ref["cash"+str(cents//100)])
            rows.append(row)
    if custom in (None, 5000000):
        assert desk.checked == set(desk.details)
    return rows, errors

def overview(rows, mode):
    selected = [r for r in rows if r["mode"] == mode or mode == "both"]
    if not selected:
        return None
    worst = min(selected, key=lambda r: r["net"])
    deepest = min(selected, key=lambda r: r["dd"])
    return rounded(dict(cash=selected[0]["cash"], mode=mode, n=len(selected),
                        requested=sum(r["requested"] == 5 for r in selected),
                        first=sum(r["first"] == 5 for r in selected), first_none=sum(not r["first"] for r in selected),
                        full=sum(r["full"] for r in selected), no_trade=sum(not r["ever"] for r in selected),
                        missed=sum(r["missed"] for r in selected), delayed=sum(r["extra"] > 0 for r in selected),
                        wins=sum(r["net"] > 0 for r in selected), losses=sum(r["net"] < 0 for r in selected),
                        fees=mean(r["fees"] for r in selected), avg=mean(r["pct"] for r in selected),
                        median=median(r["pct"] for r in selected), worst=worst["start"], net=worst["net"],
                        pct=worst["pct"], risk_start=deepest["start"], dd=deepest["dd"],
                        flipped=sum(r["flipped"] for r in selected),
                        avg_error=mean(abs(r["vs_scaled"]) for r in selected)))


def compare_boundary(low, high):
    assert low["start"] == high["start"] and low["names"] == high["names"]
    assert abs(high["cash"]-low["cash"]-.01) < 1e-7
    return rounded(dict(start=high["start"], mode=high["mode"], qualified=high["qualified"],
                        boundary=high["cash"], request_low=low["requested"], request_at=high["requested"],
                        first_low=low["first"], first_at=high["first"], last_low=low["last"], last_at=high["last"],
                        spent_change=high["first_spent"]-low["first_spent"], fees_change=high["fees"]-low["fees"],
                        low_net=low["net"], at_net=high["net"], change=high["net"]-low["net"],
                        flipped=int(high["net"]*low["net"] < 0), dd_low=low["dd"], dd_at=high["dd"],
                        clear_low=low["end"], clear_at=high["end"]))


def save(name, rows):
    with (OUT/(name+".csv")).open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def study(rows, errors):
    OUT.mkdir(exist_ok=True)
    assert len(rows)+len(errors) == 282
    groups = {k: {r["start"]: r for r in rows if r["kind"] == k} for k in ("below", "at")}
    paired = [compare_boundary(groups["below"][d], r) for d, r in groups["at"].items() if d in groups["below"]]
    blocked = {r["start"] for r in errors if r["kind"] == "fixed"}
    fixed = [r for r in rows if r["kind"] == "fixed" and r["start"] not in blocked]
    assert len(fixed) == 4*(47-len(blocked))
    baseline = {r["start"]: r for r in fixed if r["cash"] == 50000}
    summaries = []
    for sample in ("qualified", "all"):
        for amount in SIZES:
            selected = [r for r in fixed if r["cash"] == amount and (r["qualified"] or sample == "all")]
            for mode in ("both", "dip", "jump"):
                group = overview(selected, mode)
                if not group:
                    continue
                part = [x for x in selected if mode == "both" or x["mode"] == mode]
                group.update(sample=sample, deeper=sum(r["dd"] < baseline[r["start"]]["dd"]-1e-7 for r in part),
                             later=sum(r["end"] > baseline[r["start"]]["end"] for r in part))
                summaries.append(group)
    save("paths", rows)
    save("boundary", paired)
    save("summary", summaries)
    with (OUT/"gaps.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, "start mode qualified day kind cash error".split(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(errors)
    print("paths", len(rows), "boundary pairs", len(paired), "missing", errors)


def output(rows, errors, amount, details):
    print(f"模拟本金 {amount/100:.2f} 元　原105股独立首轮　仅列启动计时可确认的41个历史起点")
    selected = [x for x in rows if x["qualified"]]
    missing = [x for x in errors if x["qualified"]]
    assert len(selected)+len(missing) == 41
    labels = {"both": "合计", "dip": "急跌", "jump": "急涨"}
    for mode, label in labels.items():
        r = overview(selected, mode)
        if not r:
            print(label+" 无完整记录")
            continue
        print(f"{label}　完成{r['n']}轮　首日五只{r['first']}轮　期内五只{r['full']}轮　全程无股{r['no_trade']}轮")
        print(f"  盈利{r['wins']}轮　亏损{r['losses']}轮　平均{r['avg']:+.2f}%　中位{r['median']:+.2f}%"
              f"　平均费用{r['fees']:.2f}元")
        if r["no_trade"] == r["n"]:
            print("  全组未成交，无法由此判断持股风险。")
            continue
        print(f"  最低结清盈亏{r['net']:+.2f}元（{r['worst']}起）　最深分钟回撤{r['dd']:.2f}%"
              f"（{r['risk_start']}起）　相对五万元盈亏反向{r['flipped']}轮")
    for x in missing:
        print("未完成", x["start"], x["day"], x["error"])
    if details:
        print("起点  方向  首日持股/期末持股  结清日  净额(元)  分钟回撤  首日股数")
        for x in selected:
            pos = " ".join(c+"×"+n for c, n in zip(x["names"].split(), x["first_qty"].split(), strict=True))
            print(f"{x['start']} {labels[x['mode']]}  {x['first']}/{x['last']}  {x['end']}  "
                  f"{x['net']:+.2f}  {x['dd']:.2f}%  {pos}")
    if missing:
        print("有未完成路径，均值只含上列已完成次数。")
    print("历史模拟含未交易轮次，未计闲置资金利息。回撤为分钟收盘峰谷差，不能当作损失上限。")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    cli = argparse.ArgumentParser(description="原105股独立首轮模拟。试算金额仅用于本次本机运算。")
    choice = cli.add_mutually_exclusive_group(required=True)
    choice.add_argument("--cash", type=parse_funds, help="假设起始金额，单位元")
    choice.add_argument("--study", action="store_true", help="重建V310研究表")
    cli.add_argument("--details", action="store_true", help="按起点展开 --cash 的结果")
    args = cli.parse_args()
    if args.details and args.study:
        cli.error("--details 与 --cash 一起用")
    result = run_paths(args.cash)
    if args.study:
        study(*result)
    else:
        output(*result, args.cash, args.details)
