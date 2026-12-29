# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_direction262.py. Offline 09:33 vs 10:00, no execution. See V262.md."""
from fractions import Fraction
from math import prod
from pathlib import Path

import pandas as pd

from check_priority259 import SIDES, quotes
from check_qmt253 import strategy
from execution_review_core import folder, get
from main_data import ROOT
from observation_core import require
from selection_core import assemble_pool, market_cache

OUT = ROOT/"v262"
HERE = Path(__file__).resolve().parent
METHODS = ("reference_previous", "reference_early", "minute_previous", "minute_early")


def direction(plan, price):
    if price < plan["below"]:
        return "dip"
    if price > plan["above"]:
        return "jump"
    return "cash"


def exact_direction(prior, price, reference):
    require(len(prior) == 20, "ETF history")
    returns = [Fraction(str(p[0])) / Fraction(str(p[1])) for p in prior[-9:]]
    today = Fraction(str(price)) / Fraction(str(reference))
    if prod(returns) * today < Fraction(96, 100):
        return "dip"
    if prod(returns[-2:]) * today > Fraction(1025, 1000):
        return "jump"
    return "cash"


def estimate(q, plan, prior, inputs):
    require(not plan["carry"], "carry is not a new decision")
    etf = inputs[q.ETF]
    require(etf["volume"] > 0 and etf["ref"] == plan["reference"], "bad ETF quote")
    ranked = q.early_order(plan, {c: inputs[c] for c in q.STOCKS})
    previous = {s: sorted(plan[s], key=lambda c: not 3 < prior[c][-1][0] < 90)[:5] for s in SIDES}
    predictions = {}
    for clock, px in [("reference", etf["ref"]), ("minute", etf["close"])]:
        mode = direction(plan, px)
        require(mode == exact_direction(prior[q.ETF], px, etf["ref"]), "ETF rounding at " + plan["day"])
        predictions[clock+"_previous"] = (mode, previous.get(mode, []))
        predictions[clock+"_early"] = (mode, ranked.get(mode, [])[:5])
    return predictions, ranked, previous


def outcome(predicted, actual, first, targets):
    require(predicted in ("cash", *SIDES) and actual in ("cash", *SIDES), "unknown direction")
    require(len(first) == len(set(first)) == (0 if predicted == "cash" else 5), "bad estimate")
    require(len(targets) == len(set(targets)) == (0 if actual == "cash" else 5), "bad targets")
    if actual == "cash":
        return "quiet" if predicted == "cash" else "false"
    if predicted == "cash":
        return "miss"
    if predicted != actual:
        return "opposite"
    return "exact" if first == targets else "names"


def compare(q, m, log, history, period):
    calendar = m.days.strftime("%Y%m%d").tolist()
    start = m.days.get_loc(log.day.iloc[0])
    state = None
    rows = []
    for i, row in enumerate(log.itertuples(), start):
        day = calendar[i]
        require(i >= 20 and day == row.day.replace("-", ""), "wrong date")
        prior = {c: history[c][i-20:i] for c in q.CODES}
        carry = bool(state and state["left"])
        if not carry:
            early = quotes(m, i, 3)
            plan = q.watch_plan(day, calendar[i-20:i], prior, early[q.ETF]["ref"], state)
            frozen = estimate(q, plan, prior, early)
        # Only the actual rule determines the next morning's holding state.
        final = quotes(m, i, 30)
        state = q.new_day(state, day, calendar[i-20:i], prior, final, {})
        actual = state["mode"]
        targets = state["targets"]
        require((actual, targets, state["left"]) == (row.mode, row.picks.split(), row.left),
                "different original path on " + row.day)
        if carry:
            continue
        anchor = final[q.ETF]
        require(actual == exact_direction(prior[q.ETF], anchor["close"], anchor["ref"]), "ten o'clock direction")
        for method in METHODS:
            forecast = frozen[0][method][0]
            first = frozen[0][method][1]
            label = outcome(forecast, actual, first, targets)
            rows.append(dict(period=period, day=row.day, method=method, forecast=forecast, actual=actual,
                             result=label, first=" ".join(first), targets=" ".join(targets),
                             reference=plan["reference"], p0933=early[q.ETF]["close"], p1000=anchor["close"],
                             below=plan["below"], above=plan["above"],
                             given_early=" ".join(frozen[1].get(actual, [])[:5]),
                             given_prev=" ".join(frozen[2].get(actual, []))))
    return pd.DataFrame(rows)


def stats(frame, scope, side):
    predicted = frame.forecast.ne("cash") if side == "any" else frame.forecast.eq(side)
    triggered = frame.actual.ne("cash") if side == "any" else frame.actual.eq(side)
    same = frame.forecast.eq(frame.actual) & triggered
    complete = frame.result.eq("exact") & same
    missed = frame.result.eq("miss") & triggered
    false = frame.result.eq("false") & predicted
    opposite_in = frame.result.eq("opposite") & triggered
    opposite_out = frame.result.eq("opposite") & predicted
    require(same.sum()+missed.sum()+opposite_in.sum() == triggered.sum(), "bad trigger count")
    require(same.sum()+false.sum()+opposite_out.sum() == predicted.sum(), "bad alert count")
    return dict(scope=scope, method=frame.method.iloc[0], side=side, dates=len(frame), alerts=predicted.sum(),
                triggers=triggered.sum(), false=false.sum(), missed=missed.sum(),
                wrong_alert=opposite_out.sum(), wrong_trigger=opposite_in.sum(), direction=same.sum(),
                names_only=(same & ~complete).sum(), exact=complete.sum(),
                given_early=(triggered & frame.targets.eq(frame.given_early)).sum(),
                given_prev=(triggered & frame.targets.eq(frame.given_prev)).sum())


def validate(frame):
    main = frame[(frame.period == "main") & frame.method.eq("minute_early")]
    require(len(main) == 840 and main.day.is_unique and main.actual.ne("cash").sum() == 47, "wrong main dates")
    require(not frame.duplicated(["day", "method"]).any(), "duplicate observations")
    fixed = pd.read_csv(HERE/"V261_comparison.csv", dtype=str).set_index("day")
    earlier = pd.read_csv(HERE/"V259_rounds.csv", dtype=str)
    prev = earlier[earlier.method.eq("previous")].set_index("day")
    require(set(main[main.actual.ne("cash")].day) == set(fixed.index) == set(prev.index), "different signal dates")
    for row in main[main.actual.ne("cash")].itertuples():
        require((row.actual, row.targets, row.given_early, row.given_prev) ==
                (fixed.loc[row.day, "side"], fixed.loc[row.day, "final"], fixed.loc[row.day, "early"],
                 prev.loc[row.day, "first"]), "different frozen names " + row.day)


def run():
    require(__debug__, "coverage audit requires assertions")
    OUT.mkdir(exist_ok=True, parents=True)
    q = strategy()
    require(q.STOCKS == sorted(pd.read_csv(HERE/"original105.csv", dtype=str).code), "membership")
    checked = market_cache(q.STOCKS, OUT)
    dates = checked[1]
    require(len(checked[0]) == 106 and len(dates) == 1437 and dates[0] == pd.Timestamp("2020-09-01")
            and dates[-1] == pd.Timestamp("2026-08-06"), "coverage")
    m = assemble_pool("original", q.STOCKS, checked[0], dates)
    require(list(m.codes) == q.CODES, "data order")
    history = {c: list(zip(m.close[:, j].tolist(), m.reference[:, j].tolist(), m.amount.iloc[:, j].tolist()))
               for j, c in enumerate(m.codes)}
    main = get(folder("original", "strict", 2, 10), "minutes")
    past = get(ROOT/"v193"/"original"/"strict", "minutes")
    past = past[past.day.str.startswith("2021-")]
    require((len(main), main.day.iloc[0], main.day.iloc[-1]) == (1105, "2022-01-04", "2026-07-28")
            and past.day.iloc[0] == "2021-01-06" and past.day.iloc[-1] == "2021-12-31", "wrong range")
    frame = pd.concat([compare(q, m, main, history, "main"), compare(q, m, past, history, "earlier")],
                      ignore_index=True)
    validate(frame)
    results = []
    for method in METHODS:
        part = frame[frame.method.eq(method)]
        primary = part[part.period.eq("main")]
        for side in ("any", *SIDES):
            results.append(stats(primary, "main", side))
            results.append(stats(part[part.period.eq("earlier")], "2021", side))
        for year, group in primary.groupby(primary.day.str[:4]):
            results.append(stats(group, year, "any"))
    summary = pd.DataFrame(results)
    events = frame[frame.result.ne("quiet")]
    frame.to_csv(OUT/"all.csv", index=False)
    events.to_csv(OUT/"events.csv", index=False)
    summary.to_csv(OUT/"summary.csv", index=False)
    print(summary[(summary.side.eq("any") & summary.scope.isin(["main","2021"])) |
                  summary.method.eq("minute_early")].to_string(index=False))
    print("verified 106 symbols 1437 days, main", len(main), "earlier", len(past))


if __name__ == "__main__":
    run()
