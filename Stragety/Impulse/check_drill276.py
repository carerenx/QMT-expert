# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_drill276.py. Offline no-trigger day audit. See V276.md."""
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import json
from math import ceil

import pandas as pd

from check_depth273 import quote, row
from check_pairs272 import batch, inputs as probe_inputs
from check_priority259 import SIDES
from check_public270 import FULL, manifest
from check_qmt253 import strategy
from check_size274 import condition
from counter_quote_core import select, snap
from execution_review_core import folder, get
from main_data import ROOT
from observation_core import require
from selection_core import assemble_pool, market_cache


OUT = ROOT/"v276"


def inputs(q, m, i, t, names):
    data = {}
    for code in names:
        j = m.codes.index(code)
        bar = m.bars[i, t, j]
        raw = dict(zip(("open", "high", "low", "close", "volume", "amount"), bar.tolist()))
        data[code] = q.quote_from(raw, m.reference[i, j])
        require(data[code]["volume"] == bar[4], "volume conversion failed")
    return data


def cost(value):
    return value*Decimal("1.00152")+max(Decimal(5), value*Decimal(".0003"))


def independent(side, names, quotes):
    # Empty five-stock budget only. Compute rounded one-lot floors and affordable shares in decimal.
    prices = {}
    floors = {}
    for c in names:
        p = quotes[c]
        prices[c] = int(min(Decimal(str(p["ref"]))*Decimal("109.5"), Decimal(str(p["close"]))*101))
        floors[c] = Decimal(ceil(cost(Decimal(prices[c]))*102+Decimal(".000001")))/100
    cash = Decimal(25000 if side == "dip" else 50000)
    budgets = dict.fromkeys(names, cash/5)
    if all(quotes[c]["volume"] > 0 for c in names) and sum(floors.values()) <= cash:
        for i, c in enumerate(sorted(sorted(names), key=floors.get, reverse=True)):
            budgets[c] = max(floors[c], cash/(5-i))
            cash -= budgets[c]
    terms = {}
    for c in names:
        limit = prices[c]
        slot = min(budgets[c], Decimal(12500))
        cap = int(quotes[c]["volume"])//10000*100
        lots = 0
        while cost(Decimal(limit)*(lots+1)) <= slot:
            lots += 1
        reason = ("容量" if cap == 0 else "") + ("、" if not cap and not lots else "") + ("预算" if not lots else "")
        terms[c] = dict(limit=limit, budget=float(slot), capacity=cap, qty=min(cap, 100*lots), shortfall=reason)
    return terms


def observe(q, m, i, state, original, groups):
    codes = q.check_names(state)
    expected = original | set(groups["dip"]) | set(groups["jump"])
    require(codes == [q.ETF]+sorted(expected), "wrong read scope")
    simulated = inputs(q, m, i, 39, codes)
    calls = []

    def read(context, names, day, time, ticks):
        require(time == 39 and day == state["day"] and names == codes and not ticks, "wrong first read")
        calls.append(time)
        return simulated

    q.snapshot = read
    q.observed_at = lambda: datetime.strptime(state["day"]+"101003", "%Y%m%d%H%M%S")
    q.read_minute(None, state, 41)
    require(calls == [39] and state["reads"]["1010"]["status"] == "ok", "wrong number of reads")
    require(not state["targets"] and not state["orders"] and not state["positions"] and not state["exhausted"]
            and state["last"] == 39 and state["budget"] is None and state["preview"] is None,
            "drill changed decision or ledger")
    return simulated


def evaluate_case(group, actual, names, original, simulated):
    require(actual["names"] == names, "wrong ten o'clock screen")
    expected = independent(group, names, simulated)
    invalid = [c for c in names if simulated[c]["outside"] and expected[c]["qty"]]
    require(actual["status"] == ("outside" if invalid else "ok"), "trial failed unexpectedly")
    added = [c for c in names if c not in original]
    report = dict(side=group, outside=int(bool(invalid)), added=" ".join(added), miss=int(bool(added)),
                  positions_missing=len(added), flagged=" ".join(invalid), checked=0, positive=0, zero=0,
                  complete=0, no_cash=0, no_volume=0, both=0, positive_added=0)
    if invalid:
        return report
    for c, values in expected.items():
        observed = actual["rows"][c]
        for k in ("qty", "limit", "capacity", "shortfall"):
            require(observed[k] == values[k], "different "+k+" for "+c)
        require(abs(observed["budget"]-values["budget"]) < 1e-6, "different budget")
    n = sum(v["qty"] > 0 for v in expected.values())
    reasons = [v["shortfall"] for v in expected.values()]
    report.update(checked=1, positive=n, zero=5-n, complete=int(n == 5),
                  no_cash=reasons.count("预算"), no_volume=reasons.count("容量"), both=reasons.count("容量、预算"),
                  positive_added=sum(expected[c]["qty"] > 0 for c in added))
    return report


def historical(q, m, truth, log):
    history = {c: list(zip(m.close[:, j].tolist(), m.reference[:, j].tolist(), m.amount.iloc[:, j].tolist()))
               for j, c in enumerate(m.codes)}
    dates = m.days.strftime("%Y%m%d").tolist()
    start = m.days.get_loc(log.iloc[0].day)
    state = None
    records = []
    days = []
    example = False
    for i, entry in enumerate(log.itertuples(), start):
        day = dates[i]
        require(day == entry.day.replace("-", "") and i >= 20, "history gap")
        prior = {c: history[c][i-20:i] for c in q.CODES}
        ten = inputs(q, m, i, 30, q.CODES)
        state = q.new_day(state, day, dates[i-20:i], prior, ten, {})
        require(state["targets"] == entry.picks.split() and state["mode"] == entry.mode
                and state["left"] == entry.left, "baseline decision mismatch")
        if state["mode"] != "cash":
            continue
        state.update(snapshot=ten, dates=dates[i-20:i], prior=prior, capital=50000., run="OBSERVE")
        groups = {s: truth.loc[(entry.day, s), "targets"].split() for s in SIDES}
        original = set()
        for s in SIDES:
            original.update(truth.loc[(entry.day, s), "group"].split())
        simulated = observe(q, m, i, state, original, groups)
        extra = sorted(set(simulated)-original-{q.ETF})
        days.append(dict(day=entry.day, original=len(original), extra=len(extra), names=" ".join(extra)))
        cases = state["reads"]["1010"]["drills"]
        for side in SIDES:
            rec = evaluate_case(side, cases[side], groups[side], original, simulated)
            records.append(dict(day=entry.day, year=entry.day[:4], targets=" ".join(groups[side]), **rec))
        if extra and not example:
            page = q.result_page(state, history_only=True)
            require("未触发日演练" in page and "无交易信号" in page, "missing drill notice")
            page = page.replace("<body>", "<body><p>历史分钟演示 · 无留档盘口，未模拟复读。五档列不作成交判断。</p>")
            (OUT/"example_drill.html").write_text(page, encoding="utf8")
            example = True
    require(len(days) == 793 and len(records) == 1586, "unexpected cash days")
    return pd.DataFrame(days), pd.DataFrame(records)


def archived_example(q):
    # Public archive only. Keep the originally sampled times in this separate example.
    first = batch(q, 1008, 1007)
    second = batch(q, 1009, 1007)
    require(first["groups"] == second["groups"], "different archived groups")
    names = [q.ETF]+sorted(first["values"])
    day = "2026-12-28"
    folder = ROOT/"v116"/day/"morning"
    files = manifest(folder, next(r[3] for r in FULL if r[1] == day))
    ten = {}
    for code in names:
        name = code+"_minute.json"
        stored = (folder/name).read_bytes()
        require([x["sha256"] for x in files if x["name"] == name] == [sha256(stored).hexdigest()],
                "changed ten o'clock archive")
        point = snap(select(json.loads(stored), code, day), day, 30)
        ten[code] = dict(ref=float(point["reference"]))
    reads = []
    for clock, group in [(1008, first), (1009, second)]:
        source = probe_inputs(clock)
        key = q.ETF+"_minute.json"
        stored = (source[1]/key).read_bytes()
        require([x["sha256"] for x in source[3] if x["code"] == q.ETF] == [sha256(stored).hexdigest()],
                "changed fund archive")
        fund = snap(select(json.loads(stored), q.ETF, day), day, 37)
        quotes = {c: quote(group, c) for c in group["values"]}
        quotes[q.ETF] = dict(ref=float(fund["reference"]))
        require(quotes[q.ETF]["ref"] == ten[q.ETF]["ref"], "fund reference changed")
        book = {c: row(q, group, c, 1) for c in group["values"]}
        reads.append(dict(status="ok", quotes=quotes, book=book))
    state = dict(mode="cash", day=day.replace("-", ""), capital=50000., targets=[], snapshot=ten)
    drills = {}
    checked = 0
    for side, group in first["groups"].items():
        drills[side] = q.cash_drill(state, side, group, reads[0]["quotes"])
        require(drills[side]["status"] == "ok", "failed archived trial")
        for r in condition(q, 1007, first, second, side, group):
            code = r["code"]
            terms = drills[side]["rows"][code]
            require(r["pair"] == "ok" and terms["qty"] == r["qty"] and terms["limit"] == r["limit"],
                    "V274 volume or limit mismatch")
            current = reads[r["read"]-1]
            result = q.depth_check(current["book"][code], reads[0]["book"][code], terms["qty"])
            require(result["total"] == r["total"] and result["lots"] == r["lots_trial"]
                    and result["shares"] == r["shares_trial"], "V274 book mismatch")
            checked += 1
    require(checked == 20, "wrong archived population")
    # Render the table in memory only. Never store these quotes as a live 10:10 / 10:11 record.
    reads[0]["drills"] = drills
    state["reads"] = {"1010": reads[0], "1011": reads[1]}
    table = q.drill_panel(state).replace("10:10 手", "10:08 手").replace("10:11 手", "10:09 手")
    require("10:10" not in table and "10:11" not in table and "需第2档" in table, "wrong example")
    style = (OUT/"example_drill.html").read_text(encoding="utf8").split("<body>")[0]
    header = """<body><small>原105股　/　腾讯公开分时　/　2026-12-28</small>
<h1>两种预算下的五档核对</h1>
<p>当日十点没有触发。沿用已封存的两组候选和 10:07 分时，比较 10:08、10:09 的卖盘。
这是独立演示，早于策略实际试算时刻。公开资料缺分钟高低价，无法核实量额是否在区间内。</p>"""
    (OUT/"example_conditions.html").write_text(style+header+table+"</body></html>", encoding="utf8")
    print("archived checks", checked)


def run():
    require(__debug__, "source audit required")
    OUT.mkdir(parents=True, exist_ok=True)
    q = strategy()
    require(q.MODE == "OBSERVE" and not q.ACCOUNT and not q.LIVE_CAPITAL and q.OBSERVE_CAPITAL == 50000.,
            "observation only")
    q.save = lambda state: None
    q._log = lambda msg: None
    checked = market_cache(q.STOCKS, OUT)
    require(len(checked[0]) == 106 and len(checked[1]) == 1437 and checked[1][0] == pd.Timestamp("2020-09-01")
            and checked[1][-1] == pd.Timestamp("2026-08-06"), "coverage")
    print("verified 106 symbols", checked[1][0], checked[1][-1], flush=True)
    m = assemble_pool("original", q.STOCKS, checked[0], checked[1])
    require(list(m.codes) == q.CODES, "universe changed")
    baseline = get(ROOT/"v260", "original")
    truth = baseline[baseline.method.eq("original")].set_index(["day", "side"])
    require(len(truth) == 1680 and truth.index.is_unique, "wrong V260 sample")
    log = get(folder("original", "strict", 2, 10), "minutes")
    require(len(log) == 1105 and log.day.iloc[0] == "2022-01-04" and log.day.iloc[-1] == "2026-07-28", "period")
    sample = historical(q, m, truth, log)
    archived_example(q)
    days = sample[0]
    cases = sample[1]
    days.to_csv(OUT/"days.csv", index=False)
    cases.to_csv(OUT/"details.csv", index=False)
    columns = ["day", "side", "targets", "added", "flagged", "checked", "positive_added"]
    cases.loc[cases.miss.eq(1) | cases.outside.eq(1), columns].to_csv(OUT/"exceptions.csv", index=False)
    summary = cases.groupby(["year", "side"], as_index=False).agg(
        cases=("day", "size"), incomplete_before=("miss", "sum"), missed_seats=("positions_missing", "sum"),
        positive_added=("positive_added", "sum"), invalid=("outside", "sum"), checked=("checked", "sum"),
        positive=("positive", "sum"), zero=("zero", "sum"), all_five=("complete", "sum"),
        no_cash=("no_cash", "sum"), no_volume=("no_volume", "sum"), both=("both", "sum"))
    require((summary.no_cash+summary.no_volume+summary.both).eq(summary.zero).all(), "missing zero reason")
    summary.to_csv(OUT/"groups.csv", index=False)
    print(summary.to_string(index=False))
    print(summary.groupby("side").sum(numeric_only=True).to_string())
    print("days", len(days), "with additions", days.extra.gt(0).sum(), "total", days.extra.sum(),
          "max", days.extra.max(), "before", days.original.sum(), "max after", (days.original+days.extra).max())


if __name__ == "__main__":
    run()
