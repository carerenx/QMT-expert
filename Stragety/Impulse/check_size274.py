# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_size274.py. Offline V253 and frozen conditional targets. See V274.md."""
from hashlib import sha256
import json
from unittest.mock import patch

import pandas as pd

import afternoon257
import check_qmt253 as core
from capital_core import BASE
from check_depth273 import quote, row
from check_pairs272 import PAIRS, batch, coverage
from execution_review_core import folder, get, verify
from main_data import ROOT
from observation_core import require
from selection_core import assemble_pool, market_cache


OUT = ROOT/"v274"


def size_terms(volume, qty):
    require(volume >= 0 and int(volume) == volume and qty >= 0 and int(qty) == qty, "non-integral quantity")
    cap = int(volume)//100
    require(qty <= cap, "over capacity")
    lots = cap//100*100
    return dict(cap_shares=cap, round_shares=lots, qty=qty, odd=qty%100 != 0,
                above=lots > qty, equal=lots == qty, below=lots < qty,
                ratio=lots/qty if qty else None)


class Sizes(core.Counter):
    """Attach size diagnostics to the in-memory mock desk before simulated submission."""
    def __init__(self, model, market):
        super().__init__(model, market)
        self.records = []

    def submit(self, op, kind, account, symbol, price_type, price, qty, name, quick, key, context):
        state = json.loads(self.saved)
        order = state["orders"][key]
        code = symbol[:6]
        buy = op == 23
        t = self.t
        j = self.indices[code]
        bar = self.m.bars[self.i, t-2, j]
        detail = size_terms(bar[4], qty)
        assert order["start"] == t and order["qty"] == qty and order["limit"] == price
        start = self.model.start_buy(state) if buy else 40
        assert t >= start
        if buy:
            budget = state["budget"][code]
            demand = int(min(budget / 1.00182, (budget-5)/1.00152) / price / 100)*100
            assert not detail["odd"]
        else:
            demand = min(state["positions"][code], self.free[code])
        assert qty == (demand if demand <= detail["cap_shares"] else detail["round_shares"])
        self.records.append(dict(day=self.day, year=self.day[:4], time=t, code=code, side="buy" if buy else "sell",
                                 batch="initial" if t == start else "later", start=start, demand=demand,
                                 capped=demand > qty, key=key, **detail))
        super().submit(op, kind, account, symbol, price_type, price, qty, name, quick, key, context)


def historical():
    if not __debug__:
        raise RuntimeError("assertions required")
    q = core.strategy()
    assert q.MODE == "OBSERVE" and not q.ACCOUNT and not q.LIVE_CAPITAL
    assert q.STOCKS == pd.read_csv(BASE/"members.csv", dtype=str).original.dropna().tolist()
    verified = market_cache(q.STOCKS, OUT)
    dates = verified[1]
    assert len(verified[0]) == 106 and len(dates) == 1437 and str(dates[0].date()) == "2020-09-01"
    print("verified 106 symbols", dates[0], dates[-1], flush=True)
    market = assemble_pool("original", q.STOCKS, verified[0], dates)
    option = get(ROOT/"v244", "risk").query("pool == 'original' and rule == 'strict' and age == 2 and rest == 10")
    assert len(option) == 1
    data = verify(market, option.iloc[0])
    log = get(folder("original", "strict", 2, 10), "minutes")
    desk = Sizes(q, market)
    with patch.object(core, "Counter", return_value=desk):
        replay = core.replay(q, market, log, data[0], data[2], data[1])
    frame = pd.DataFrame(desk.records)
    assert len(frame) == 554 and frame.key.is_unique and len(replay) == 1105
    assert replay.fills.sum() == 560 and replay.cancels.sum() == 44
    frame.to_csv(OUT/"orders.csv", index=False)
    keys = ["year", "side", "batch"]
    def summarize(records):
        return records.groupby(keys, as_index=False).agg(
            orders=("key", "size"), odd=("odd", "sum"), above=("above", "sum"), equal=("equal", "sum"),
            below=("below", "sum"), capped=("capped", "sum"), median_ratio=("ratio", "median"))
    total = summarize(frame.assign(year="all"))
    pd.concat([summarize(frame), total], ignore_index=True).to_csv(OUT/"sizes.csv", index=False, float_format="%.4f")
    print(total.to_string(index=False))
    print("odd lots", frame.loc[frame.odd, ["day", "code", "qty", "cap_shares", "round_shares"]].to_dict("records"))


def names_for(label, first, second):
    if label == 1007:
        groups = first["groups"]
        require(groups == second["groups"] and groups is not None, "conditional groups changed")
    else:
        raw = afternoon257.LADDER.read_bytes()
        require(sha256(raw).hexdigest() == afternoon257.FROZEN, "pre-open ladder changed")
        groups = json.loads(raw)
        require(groups["day"] == afternoon257.DAY and
                set(first["rows"]) == set(afternoon257.symbols())-{"510300"}, "different afternoon coverage")
    require(set(first["rows"]) == set(second["rows"]), "second batch changed")
    return {name: groups[name][:5] for name in ("dip", "jump")}


def calculate(q, day, mode, names, quotes):
    require(mode in ("dip", "jump") and len(names) == len(set(names)) == 5, "bad direction or group")
    state = dict(day=day.replace("-", ""), mode=mode, targets=names, opening={}, positions={}, orders={},
                 exhausted=[], exposure=.5 if mode == "dip" else 1., last=39, budget=None, refill=False, halt="",
                 refs={code: quotes[code]["ref"] for code in names})
    trial = q.propose(state, 41, quotes, 50000., {})
    orders = {o["code"]: o for o in trial}
    require(len(orders) == len(trial) and set(orders) <= set(names), "duplicate or unplanned order")
    results = {}
    for code in names:
        point = quotes[code]
        cash = state["budget"][code]
        limit = q.limit_price(point, 1)
        qty = orders.get(code, {}).get("qty", 0)
        if qty:
            require(orders[code]["side"] == 1 and orders[code]["limit"] == limit, "not original limit")
        # Independent whole-lot budget check with the same cost schedule.
        demand = 0
        while q.reserve((demand+100)*limit) <= cash:
            demand += 100
        terms = size_terms(point["volume"], qty)
        require(qty == min(demand, terms["round_shares"]) and not terms["odd"], "budget mismatch")
        results[code] = dict(limit=q.book_cents(limit), demand=demand, unrequested=demand-qty,
                             budget=round(cash, 4), price_band=3 < point["close"] < 90, **terms)
    return results


def coverage_change(q, current, start, terms, tick):
    qty = terms["qty"]
    cap = terms["round_shares"]
    require(0 < qty <= cap and not qty % 100 and not cap % 100, "not a positive buy")
    require(start["limit"] == terms["limit"], "reference limit changed")
    results = {}
    for key, shares in [("cap", cap), ("trial", qty)]:
        native = q.depth_check(current, start, shares)
        require(native is not None, "book not verified")
        independent = coverage(1, terms["limit"], shares//100, tick)
        require(native["total"] == independent["depth"] and native["margin"] == independent["margin"]
                and bool(native["lots"]) == (independent["status"] == "ok")
                and (native["lots"] == 1) == independent["first"], "independent check differs")
        results[key] = native
    detail = results["trial"]
    output = dict(top=detail["top"], total=detail["total"], status=detail["status"], margin=detail["margin"])
    for unit in ("lots", "shares"):
        a = results["cap"][unit]
        b = detail[unit]
        require(not a or 0 < b <= a, "smaller quantity cannot lose coverage")
        output[unit+"_cap"] = a
        output[unit+"_trial"] = b
        output[unit+"_top_gain"] = a != 1 and b == 1
        output[unit+"_full_gain"] = not a and bool(b)
    return output


def condition(q, label, first, second, mode, names):
    require(set(names) <= set(first["values"]) and set(names) <= set(second["values"]), "quote missing")
    quotes = {c: quote(first, c) for c in names}
    day = first["rows"][names[0]]["day"]
    calculations = calculate(q, day, mode, names, quotes)
    rows = []
    for code in names:
        terms = calculations[code]
        a = first["rows"][code]
        b = second["rows"][code]
        require(a["day"] == day == b["day"] and a["label"] == b["label"] == label, "mixed pair")
        require(a["lots"]*100 == terms["round_shares"], "capacity mismatch")
        state = "ok"
        if a["status"] != "ok" or b["status"] != "ok":
            state = "untimed"
        elif first["values"][code]["reference"] != second["values"][code]["reference"]:
            state = "reference_changed"
        elif not terms["qty"]:
            state = "zero"
        for i, group in enumerate([first, second]):
            item = dict(day=day, label=label, mode=mode, code=code, read=i+1, pair=state,
                        clock=group["rows"][code]["clock"], **terms)
            if state == "ok":
                current = row(q, group, code, 1)
                start = row(q, first, code, 1)
                item.update(coverage_change(q, current, start, terms, group["ticks"][code]))
            rows.append(item)
    return rows


def summary(frame):
    output = []
    for key, group in frame.groupby(["label", "mode", "read"]):
        valid = group.loc[group.pair == "ok"]
        item = dict(label=key[0], mode=key[1], read=key[2], seats=len(group),
                    outside_band=(~group.price_band).sum(), untimed=group.pair.eq("untimed").sum(),
                    changed_ref=group.pair.eq("reference_changed").sum(), zero=group.qty.eq(0).sum(),
                    checked=len(valid), above=valid.above.sum(), equal=valid.equal.sum(),
                    curtailed=(group.unrequested > 0).sum(), missing_shares=group.unrequested.sum())
        for unit in ("lots", "shares"):
            for size in ("cap", "trial"):
                col = valid[unit+"_"+size]
                item[unit+"_"+size+"_top"] = col.eq(1).sum()
                item[unit+"_"+size+"_full"] = col.gt(0).sum()
            for name in ("top", "full"):
                gain = valid[unit+"_"+name+"_gain"].sum()
                require(gain == item[unit+"_trial_"+name]-item[unit+"_cap_"+name], "gain mismatch")
        output.append(item)
    return pd.DataFrame(output)


def public():
    q = core.strategy()
    require(q.MODE == "OBSERVE" and not q.ACCOUNT and not q.LIVE_CAPITAL, "observation only")
    rows = []
    for label, a, b in PAIRS:
        first = batch(q, a, label)
        second = batch(q, b, label)
        groups = names_for(label, first, second)
        for mode, names in groups.items():
            rows.extend(condition(q, label, first, second, mode, names))
    frame = pd.DataFrame(rows)
    require(len(frame) == 60 and not frame.duplicated(["label", "mode", "code", "read"]).any(), "incomplete scope")
    result = summary(frame)
    frame.convert_dtypes().to_csv(OUT/"checks.csv", index=False)
    result.to_csv(OUT/"conditional.csv", index=False)
    print(result.to_string(index=False))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    public()
    historical()
