# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_early261.py. Historical HTML and ordering only. See V261.md."""
from pathlib import Path

import pandas as pd

from check_priority259 import SIDES, quotes
from check_qmt253 import strategy
from execution_review_core import folder, get
from main_data import ROOT
from observation_core import require
from selection_core import assemble_pool, market_cache

OUT = ROOT / "v261"


def sample(m, q, i):
    inputs = {}
    for j, c in enumerate(m.codes):
        if c == q.ETF:
            continue
        bar = m.bars[i, 3, j]
        row = dict(zip(("open", "high", "low", "close", "volume", "amount"), bar.tolist()))
        value = q.quote_from(row, m.reference[i, j])
        require(value["volume"] == bar[4], "volume conversion")
        inputs[c] = value
    return inputs


def run():
    require(__debug__, "source audit needed")
    OUT.mkdir(parents=True, exist_ok=True)
    q = strategy()
    checked = market_cache(q.STOCKS, OUT)
    require(len(checked[0]) == 106 and len(checked[1]) == 1437 and checked[1][0] == pd.Timestamp("2020-09-01")
            and checked[1][-1] == pd.Timestamp("2026-08-06"), "coverage")
    m = assemble_pool("original", q.STOCKS, checked[0], checked[1])
    require(list(m.codes) == q.CODES, "universe")
    baseline = get(ROOT/"v260", "original")
    truth = baseline[baseline.method.eq("early")].set_index(["day", "side"])
    require(len(truth) == 1680 and truth.index.is_unique, "comparison set")
    rounds = pd.read_csv(Path(__file__).with_name("V259_rounds.csv"), dtype=str)
    fixed = rounds[rounds.method.eq("early")].set_index("day")
    require(len(fixed) == 47 and fixed.index.is_unique, "triggered sample")
    log = get(folder("original", "strict", 2, 10), "minutes")
    history = {c: list(zip(m.close[:, j].tolist(), m.reference[:, j].tolist(), m.amount.iloc[:, j].tolist()))
               for j, c in enumerate(m.codes)}
    dates = m.days.strftime("%Y%m%d").tolist()
    start = m.days.get_loc(log.iloc[0].day)
    state = None
    tested = 0
    flags = 0
    comparisons = []
    for i, row in enumerate(log.itertuples(), start):
        day = dates[i]
        require(day == row.day.replace("-", "") and i >= 20, "calendar")
        prior = {c: history[c][i-20:i] for c in q.CODES}
        carry = bool(state and state["left"])
        if not carry:
            plan = q.watch_plan(day, dates[i-20:i], prior, m.reference[i, 0], state)
            early = sample(m, q, i)
            groups = q.early_order(plan, early)
            flags += sum(x["outside"] for x in early.values())
            plan["early"] = dict(status="ok", label=q.stamp(day, 3), quotes=early, groups=groups)
            for side in SIDES:
                require(groups[side] == truth.loc[(row.day, side), "group"].split(), "ten names mismatch")
                tested += 1
        final = quotes(m, i, 30)
        state = q.new_day(state, day, dates[i-20:i], prior, final, {})
        require(state["targets"] == row.picks.split() and state["mode"] == row.mode and state["left"] == row.left,
                "decision changed")
        if carry or row.mode == "cash":
            continue
        state.update(snapshot=final, capital=50000.)
        first = groups[row.mode][:5]
        actual = state["targets"]
        agreed = len(set(actual) & set(first))
        require(first == fixed.loc[row.day, "first"].split() and actual == fixed.loc[row.day, "targets"].split(),
                "frozen signal mismatch")
        text = q.early_changes(plan, state)
        require(("前五命中 {} / 5".format(agreed) in text) and (("顺序一致" in text) == (first == actual)),
                "wrong displayed result")
        for c in set(first) ^ set(actual):
            require(c in text, "missing difference")
        comparisons.append(dict(day=row.day, side=row.mode, early=" ".join(first), final=" ".join(actual),
                                hit=agreed, exact=int(first == actual)))
        if first != actual:
            prices = quotes(m, i, 39)
            orders = q.propose(state, 41, prices, 50000., {})
            state["preview"] = dict(orders=orders)
            path = OUT/("example_"+day+".html")
            path.write_text(q.watch_page(plan, history_only=True), encoding="utf-8")
            path.with_name(path.stem+"_result.html").write_text(q.result_page(state, plan, history_only=True),
                                                               encoding="utf-8")
    evidence = pd.DataFrame(comparisons)
    require(len(log) == 1105 and tested == 1680 and len(evidence) == 47 and evidence.exact.sum() == 45
            and evidence.hit.sum() == 232, "population mismatch")
    evidence.to_csv(OUT/"comparison.csv", index=False)
    print("verified 106 symbols, 1105 days, 1680 lists, 47 signals, 45 exact, 232 hits, outside flags", flags)
    print(evidence[evidence.exact.eq(0)].to_string(index=False))


if __name__ == "__main__":
    run()
