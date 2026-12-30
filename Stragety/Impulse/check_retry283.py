# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_retry283.py。仅离线模拟，原105，V283.md。
# 首批部分调用后保留未送股的原预算，回报齐全后仅在原窗口重新取价。零笔、未知、卖出不变。
from math import fsum
from pathlib import Path

import pandas as pd

from capital_core import BASE
from check_budget250 import affordable
from check_partial282 import BranchCounter, baseline, branch, describe
from check_window281 import model
from execution_review_core import limit_at
from main_data import ROOT
from observation_core import require
from selection_core import assemble_pool, market_cache


OUT = ROOT/"v283"
GROUPS = ("entry", "add")


def apply_skip(q, previous, state, minute, at, step, remaining, entered):
    partial = (entered and remaining and minute == q.start_buy(state) and not state["halt"]
               and all(item["side"] == 1 for item in remaining))
    if not partial:
        return previous(state, minute, at, step, remaining, entered)
    require(state["budget"] is not None and all(key in state["orders"] for key in entered),
            "missing budget or earlier orders")
    require(all(o["key"] not in state["orders"] and o["code"] in state["budget"]
                and o["code"] not in state["exhausted"] for o in remaining), "unknown unsent order")
    # A single atomic save is important: do not persist an intermediate list of exhausted names.
    state["last"] = max(state["last"], minute)
    state.setdefault("window_misses", []).append(dict(minute=minute, at=at.isoformat(), step=step,
                                                       unsent=[o["code"] for o in remaining], entered=list(entered)))
    q.save(state)


class Resume(BranchCounter):
    def __init__(self, market):
        super().__init__(market)
        self.install()

    def install(self):
        q = self.model
        old = q.skip_window
        q.skip_window = lambda *args: apply_skip(q, old, *args)

    def reset(self, i):
        super().reset(i)
        self.budget_at_cut = {}
        self.retry_at = {}
        self.ready_at = None

    def save(self, data):
        super().save(data)
        if data.get("window_misses") and not self.budget_at_cut and self.cut:
            self.budget_at_cut = data["budget"].copy()

    def snapshot(self, context, names, day, t, observed_ticks=None):
        quotes = super().snapshot(context, names, day, t, observed_ticks)
        if self.cut and self.delayed and self.ready_at is None and self.t > self.start:
            self.ready_at = self.t
        return quotes

    def submit(self, op, kind, account, symbol, price_type, price, qty, name, quick, key, context):
        state = self.read_state()
        code = symbol[:6]
        if op == 23 and self.cut and self.t > self.start and state.get("window_misses"):
            earlier = {k: o for k, o in self.model.outstanding(state).items() if o["start"] < self.t}
            require(not earlier and not state["halt"] and self.t < self.start+20, "before reconciliation")
            if code in state["window_misses"][0]["unsent"] and code not in self.retry_at:
                require(self.budget_at_cut[code] == state["budget"][code], "new allocation")
                require(all(o["filled"] == o["final"] for o in
                            (state["orders"][k] for k in self.sent)), "unresolved original batch")
                j = self.indices[code]
                bar = self.m.bars[self.i, self.t-2, j]
                expected = limit_at(1, bar[3], self.m.reference[self.i, j])
                capacity = int(bar[4]*.01)//100*100
                target = min(capacity, affordable(self.budget_at_cut[code], expected))
                require(price == expected and qty == target and qty > 0, "recomputed request mismatch")
                self.retry_at[code] = self.t
        super().submit(op, kind, account, symbol, price_type, price, qty, name, quick, key, context)

    def verify_omissions(self, orders, missing):
        if not self.cut:
            return super().verify_omissions(orders, missing)
        group = [o for o in orders if o.code in missing and o.side == 1]
        require(all(self.start < o.minute < self.start+20 for o in group), "out of window")
        require({o.code for o in group} == self.retry_at.keys(), "unverified retry codes")

    def step(self, i, prior, cut=None):
        record = super().step(i, prior, cut)
        record.update(retry=self.retry_at.copy(), ready=self.ready_at, allocation=self.budget_at_cut.copy())
        return record


def deviation(counter, i, left, right):
    names = set(left) | set(right)
    return fsum(abs(left.get(c, 0)-right.get(c, 0))*counter.m.close[i, counter.indices[c]] for c in sorted(names))


def changed_names(base, trial, cut):
    records = []
    for original in base["first"][cut:]:
        code = original.code
        later = [o for o in trial["orders"] if o.side == 1 and o.code == code]
        first = later[0] if later else None
        require((first.minute if first else None) == trial["retry"].get(code), "wrong retry")
        n = sum(o.qty for o in later)
        records.append(dict(day=base["day"], sent=cut, phase=base["phase"], mode=base["mode"],
                            code=code, initial=base["minute"], ready=trial["ready"], old_price=original.limit,
                            old_size=original.submit, new_minute=first.minute if first else None,
                            new_price=first.limit if first else None, new_size=first.submit if first else None,
                            gross_budget=trial["allocation"][code], orders=len(later), bought=n,
                            short_qty=base["pos"].get(code, 0)-trial["pos"].get(code, 0)))
    return records


def residual(market, i, code, budget, outcome, source):
    """Post-hoc audit of the first repeat opportunity for batches after full execution."""
    orders = [o for o in outcome["orders"] if o.code == code and o.side == 1]
    first = orders[0]
    affected = [o for o in outcome["orders"] if o.side == 1 and o.minute == first.minute]
    require(all(o.submit == o.qty for o in affected), "use only fully filled batches here")
    next_minute = max(f.detail for f in outcome["fills"] if f.start == first.minute)
    require(first.minute + 2 <= next_minute < outcome["minute"] + 20, "not in retry range")
    last_details = " ".join(sorted({f.code for f in outcome["fills"]
                                    if f.start == first.minute and f.detail == next_minute}))
    j = market.codes.index(code)
    bar = market.bars[i, next_minute-2, j]
    price = limit_at(1, bar[3], market.reference[i, j])
    cost = price*100
    reserve = cost*1.00152 + max(5., cost*.0003)
    left = budget-first.qty*first.price-first.fee
    capacity = int(bar[4]*.01)//100*100
    qty = min(affordable(left, price), capacity)
    require(capacity >= 100 and (orders[1].submit if len(orders) > 1 else 0) == qty
            and (not qty or orders[1].minute == next_minute), "different second proposal")
    return dict(day=outcome["day"], code=code, source=source, start=first.minute, size=first.submit,
                fill_price=first.price, fee=first.fee, left=left, minute=next_minute, price=price,
                one_lot=reserve, difference=left-reserve, capacity=capacity, qty=qty, last_details=last_details)


def comparison(counter, base, first, old, new, cut):
    a = describe(base, old, cut)
    b = describe(base, new, cut)
    require(b["settled"] and a["settled"] and a["end"] == b["end"], "not common settlement")
    require(old[first]["first"] == new[first]["first"], "previously sent orders changed")
    if not cut:
        require(a == b and old == new_without_diagnostics(new), "empty batch changed")
    ref = base[first]
    original = old[first]
    later = new[first]
    output = dict(day=ref["day"], phase=ref["phase"], mode=ref["mode"], size=len(ref["first"]),
                  sent=cut, end=a["end"], minute=ref["minute"], ready=later["ready"],
                  later_orders=len(later["orders"])-len(original["orders"]),
                  original_error=deviation(counter, first, ref["pos"], original["pos"]),
                  retry_error=deviation(counter, first, ref["pos"], later["pos"]),
                  same_positions=ref["pos"] == later["pos"], still_missing=b["lost"],
                  before_cash=a["cash_at_exit_diff"], after_cash=b["cash_at_exit_diff"],
                  before_abs=abs(a["cash_at_exit_diff"]), after_abs=abs(b["cash_at_exit_diff"]),
                  stranded_change=b["stranded_diff"]-a["stranded_diff"], exit_shift=b["last_held_shift"],
                  before_stock=a["market_diff"], after_stock=b["market_diff"])
    return output


def new_without_diagnostics(sequence):
    return {i: {k: v for k, v in row.items() if k not in ("ready", "retry", "allocation")}
            for i, row in sequence.items()}


def stats(frame):
    results = []
    for group, data in [("partial", frame[frame.sent > 0]), ("one", frame[frame.sent == 1])]:
        for label in (*GROUPS, "both"):
            part = data if label == "both" else data[data.phase == label]
            cash = part.after_abs-part.before_abs
            exposure = part.retry_error-part.original_error
            results.append(dict(group=group, phase=label, cases=len(part), days=part.day.nunique(),
                                previous=part.original_error.median(), updated=part.retry_error.median(),
                                stock_closer=(exposure < -1e-6).sum(), stock_farther=(exposure > 1e-6).sum(),
                                exact=part.same_positions.sum(), residual=part.still_missing.sum(),
                                abs_before=part.before_abs.median(), abs_after=part.after_abs.median(),
                                cash_closer=(cash < -1e-6).sum(), cash_farther=(cash > 1e-6).sum(),
                                max_gap=part.after_abs.max(), min_change=part.after_cash.min(),
                                max_change=part.after_cash.max(), stranded=(part.stranded_change > 0).sum(),
                                last_shift=(part.exit_shift != 0).sum()))
    return pd.DataFrame(results)

def run(output=OUT, counter_type=Resume):
    require(__debug__, "assertions required")
    output.mkdir(exist_ok=True, parents=True)
    codes = pd.read_csv(BASE/"members.csv", dtype=str).original.dropna().tolist()
    require(codes == model().STOCKS, "pool")
    cached = market_cache(codes, output)
    require(len(cached[0]) == 106 and len(cached[1]) == 1437, "coverage")
    print("audited", len(cached[0]), cached[1][0], cached[1][-1], flush=True)
    market = assemble_pool("original", codes, cached[0], cached[1])
    control = BranchCounter(market)
    reference = baseline(control)
    base = reference[0]
    experiment = counter_type(market)
    records = []
    observed = []
    scenarios = {}
    for i, seed in reference[1].items():
        for cut in range(len(base[i]["first"])):
            old = branch(control, base, seed, i, cut)
            scenarios[i, cut] = old
            observed.append(describe(base, old, cut))
    original = pd.DataFrame(observed).to_csv(index=False, float_format="%.6f", lineterminator="\n")
    require(original == (Path(__file__).parent/"V282_cases.csv").read_text(encoding="utf8"), "V282 differs")
    print("V282 all cases reproduced", len(observed), flush=True)
    details = []
    examples = []
    for (i, cut), old in scenarios.items():
        try:
            trial = branch(experiment, base, reference[1][i], i, cut)
            records.append(comparison(experiment, base, i, old, trial, cut))
            if cut:
                changes = changed_names(base[i], trial[i], cut)
                details.extend(changes)
                for row in changes:
                    if row["short_qty"] != 0:
                        for label, item in (("original", base[i]), ("recalculated", trial[i])):
                            audit = residual(market, i, row["code"], row["gross_budget"], item, label)
                            examples.append(dict(sent=cut, **audit))
        except Exception:
            print("failure", base[i]["day"], cut, experiment.day, experiment.t, flush=True)
            raise
    cases = pd.DataFrame(records)
    names = pd.DataFrame(details)
    require(len(cases) == 272 and cases.sent.gt(0).sum() == 216 and not cases.duplicated(["day","sent"]).any(),
            "missing cases")
    require((cases[cases.sent>0]["size"]-cases[cases.sent>0].sent).sum() == len(names), "missing details")
    result = stats(cases)
    pd.DataFrame(examples).to_csv(output/"qty.csv", index=False, float_format="%.6f")
    cases.to_csv(output/"cases.csv", index=False, float_format="%.6f")
    names.to_csv(output/"names.csv", index=False, float_format="%.6f")
    result.to_csv(output/"summary.csv", index=False, float_format="%.6f")
    print(result.to_string(index=False))
    print("names", len(names), "first late submissions", names.new_minute.notna().sum(),
          "bought", names.bought.gt(0).sum(), "waiting", (names.ready-names.initial).value_counts().to_dict())


if __name__ == "__main__":
    run()
