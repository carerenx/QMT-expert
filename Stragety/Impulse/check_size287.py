# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_size287.py。先生成V286本机历史观察文件，见V287.md。
# 模拟首批计算前记录净可用款与当前持仓，按观察值独立复核预算、整手、限价，不连接账户。
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from zipfile import ZipFile

import pandas as pd

from check_partial282 import BranchCounter, baseline
from check_resume284 import model
from main_data import ROOT
from observation_core import require
from review_observe286 import parse, screen
from selection_core import assemble_pool, market_cache
from size_observe287 import estimate


OUT = ROOT/"v287"
HERE = Path(__file__).parent


class Capture(BranchCounter):
    load_script = staticmethod(model)

    def __init__(self, market):
        super().__init__(market)
        self.before = {}
        self.budgets = {}
        q = self.model
        propose = q.propose

        def record(state, minute, quotes, cash, free):
            today = state["day"]
            take = (state["targets"] and minute == q.start_buy(state)
                    and set(state["positions"]) <= set(state["targets"]))
            if take:
                require(today not in self.before and not q.outstanding(state) and not state["halt"]
                        and state["positions"] == self.pos and abs(cash-self.cash) < 1e-6, "balance")
                require(not any(o["side"] == 1 for o in state["orders"].values()), "buy already started")
                self.before[today] = dict(cash=cash, held=self.pos.copy(), minute=minute,
                                          quotes={c: quotes[c] for c in state["targets"]})
            requests = propose(state, minute, quotes, cash, free)
            if take:
                self.budgets[today] = state["budget"].copy()
            return requests
        q.propose = record


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    require(__debug__, "assertions required")
    codes = model().STOCKS
    cached = market_cache(codes, OUT)
    require(len(cached[0]) == 106 and len(cached[1]) == 1437, "coverage")
    print("audited", len(cached[0]), cached[1][0], cached[1][-1], flush=True)
    m = assemble_pool("original", codes, cached[0], cached[1])
    counter = Capture(m)
    result = baseline(counter)
    base = result[0]
    previous = None
    records = []
    original = pd.read_csv(HERE/"V286_pairs.csv", dtype={"code": str}).set_index(["day", "code"])
    require(len(counter.before) == len(result[1]) == 56, "coverage")
    with ZipFile(ROOT/"v286"/"historical_only.zip") as archive:
        require(len(archive.namelist()) == len(base) == 1105 and archive.testzip() is None, "archive")
        for i, source in base.items():
            day = source["day"].replace("-", "")
            state = parse(archive.read(day+".json"))
            info = screen(state, previous)
            previous = state
            require(info["day"] == day and info["targets"] == source["picks"].split()
                    and info["mode"] == source["mode"] and info["left"] == source["left"], "signal")
            require((info["fresh"] or info["refill"]) == (i in result[1]) == (day in counter.before), "timing")
            if i not in result[1]:
                continue
            item = counter.before[day]
            expected_minute = 60 if info["rotation"] else 41
            require(expected_minute == item["minute"], "rotation")
            points = state["rotation_read"] if info["rotation"] else state["reads"]["1010"]
            require(item["quotes"] == points["quotes"], "quotes differ")
            trial = estimate(state, info, Decimal(str(item["cash"])), item["held"])
            cents = Decimal(str(item["cash"])).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            rounded = estimate(state, info, cents, item["held"])
            reference = {o.code: o for o in source["first"]}
            category = "add" if info["refill"] else "rotation" if info["rotation"] else "entry"
            for code in info["targets"]:
                current = trial[code]
                order = reference.pop(code, None)
                actual = order.submit if order else 0
                limit = round(order.limit*100) if order else None
                budget = counter.budgets[day].get(code, 0.)
                fixed = None
                if info["fresh"]:
                    checked = original.loc[(source["day"], code)]
                    require(checked.initial == actual and checked.held_open == current["held"], "V286 differs")
                    fixed = int(checked.preview)
                records.append(dict(day=source["day"], mode=source["mode"], category=category,
                                    minute=expected_minute, code=code, cash=item["cash"], held=current["held"],
                                    budget=budget, calculated_budget=current["budget"], capacity=current["capacity"],
                                    fixed=fixed, actual=actual, calculated=current["qty"], limit_cents=limit,
                                    cash_to_cent=float(cents), qty_to_cent=rounded[code]["qty"],
                                    calculated_cents=current["limit_cents"], reason=current["reason"],
                                    same_qty=actual == current["qty"], same_limit=limit == current["limit_cents"]
                                    if order else None, same_budget=abs(budget-current["budget"]) < 1e-6))
            require(not reference, "unexpected order")
    pairs = pd.DataFrame(records)
    pairs.to_csv(OUT/"pairs.csv", index=False, float_format="%.6f")
    groups = pairs.groupby(["day", "category", "mode", "minute"])
    days = groups.agg(cash=("cash", "first"), held=("held", lambda x: (x > 0).sum()),
                      requested=("actual", lambda x: (x > 0).sum()), matched=("same_qty", "sum"),
                      budget_matched=("same_budget", "sum"), qty=("calculated", "sum")).reset_index()
    days.to_csv(OUT/"days.csv", index=False, float_format="%.6f")
    print(days.groupby("category")[["matched", "budget_matched", "requested", "held"]].sum())
    print(pairs.loc[~pairs.same_qty | ~pairs.same_budget | pairs.same_limit.eq(False)].to_string(index=False))
    print("after rounding differences", int(pairs.calculated.ne(pairs.qty_to_cent).sum()))
    print("limit", pairs.same_limit.value_counts(dropna=False).to_dict(), "zero",
          pairs.loc[pairs.calculated.eq(0), "reason"].value_counts().to_dict())


if __name__ == "__main__":
    run()
