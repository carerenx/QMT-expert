# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_priority259.py. Historical ordering only. See V259.md."""
import math
from pathlib import Path

import pandas as pd

from check_preopen255 import interval
from check_qmt253 import strategy
from execution_review_core import folder, get
from main_data import ROOT
from observation_core import require
from selection_core import assemble_pool, market_cache

OUT = ROOT / "v259"
HERE = Path(__file__).resolve().parent
SIDES = ("dip", "jump")
METHODS = ("original", "possible", "previous", "early")


def reason(quote):
    price = quote["close"]
    volume = quote["volume"]
    ref = quote["ref"]
    require(all(math.isfinite(x) for x in (price, volume, ref)) and min(price, ref) > 0 and volume >= 0,
            "bad price or volume")
    flags = []
    if not 3 < price < 90:
        flags.append("price")
    if abs(price/ref - 1) >= .093:
        flags.append("move")
    if volume == 0:
        flags.append("volume")
    return "+".join(flags) or "ok"


def arrange(plan, previous, early):
    codes = set(plan["dip"])
    require(codes == set(plan["jump"]) and len(codes) == len(plan["dip"]) == len(plan["jump"]),
            "inconsistent rank lists")
    require(codes <= previous.keys() and codes <= early.keys(), "missing input")
    preferred = dict(original=codes,
                     possible={c for c in codes if interval(previous[c]) is not None},
                     previous={c for c in codes if 3 < previous[c] < 90},
                     early={c for c in codes if reason(early[c]) == "ok"})
    return {method: {side: sorted(plan[side], key=lambda c: c not in group) for side in SIDES}
            for method, group in preferred.items()}


def measure(order, targets):
    require(len(targets) == 5 and len(set(targets)) == 5 and set(targets) <= set(order), "wrong targets")
    ranks = [order.index(c) + 1 for c in targets]
    return dict(exact=int(targets == order[:5]), hits=sum(r <= 5 for r in ranks),
                outside=sum(r > 10 for r in ranks), missed=int(max(ranks) > 10), depth=max(ranks))


def quotes(m, i, t):
    return {c: dict(close=float(m.bars[i, t, j, 3]), volume=float(m.bars[i, t, j, 4]),
                    ref=float(m.reference[i, j])) for j, c in enumerate(m.codes)}


def review(q, m, log):
    require(list(m.codes) == list(q.CODES), "source column mismatch")
    history = {c: list(zip(m.close[:, j].tolist(), m.reference[:, j].tolist(), m.amount.iloc[:, j].tolist()))
               for j, c in enumerate(m.codes)}
    dates = m.days.strftime("%Y%m%d").tolist()
    start = m.days.get_loc(log.iloc[0].day)
    prior_state = None
    scores = []
    loads = []
    failures = []
    misses = []
    for i, row in enumerate(log.itertuples(), start):
        day = dates[i]
        require(day == row.day.replace("-", "") and i >= 20, "calendar gap")
        prior = {c: history[c][i-20:i] for c in q.CODES}
        carry = bool(prior_state and prior_state["left"])
        if not carry:
            plan = q.watch_plan(day, dates[i-20:i], prior, m.reference[i, 0], prior_state)
            previous = {c: prior[c][-1][0] for c in q.STOCKS}
            early = quotes(m, i, 3)
            orders = arrange(plan, previous, early)
            for name, tables in orders.items():
                loads.append(dict(day=row.day, method=name,
                                  both5=len(set(tables["dip"][:5]) | set(tables["jump"][:5])),
                                  both10=len(set(tables["dip"][:10]) | set(tables["jump"][:10]))))
        # No ten o'clock quote or signal was supplied to the four planning methods.
        final = quotes(m, i, 30)
        state = q.new_day(prior_state, day, dates[i-20:i], prior, final, {})
        require(state["mode"] == row.mode and state["targets"] == row.picks.split() and state["left"] == row.left,
                "signal mismatch " + row.day)
        prior_state = state
        if carry:
            continue
        for side in SIDES:
            correct = [c for c in plan[side] if reason(final[c]) == "ok"][:5]
            triggered = side == row.mode
            require(not triggered or correct == state["targets"], "ten o'clock rank mismatch")
            for name, tables in orders.items():
                predicted = tables[side]
                counts = measure(predicted, correct)
                scores.append(dict(day=row.day, side=side, triggered=int(triggered), method=name,
                                   targets=" ".join(correct), first=" ".join(predicted[:5]), **counts))
            head = orders["early"][side][:5]
            if head != correct:
                for code in plan[side]:
                    if (code in head) == (code in correct):
                        continue
                    failures.append(dict(day=row.day, side=side, triggered=int(triggered), code=code,
                                         rank=plan[side].index(code)+1, previous=previous[code],
                                         role="entered" if code in correct else "left",
                                         early_rank=orders["early"][side].index(code)+1,
                                         p0933=early[code]["close"], p1000=final[code]["close"],
                                         ref=final[code]["ref"], at0933=reason(early[code]),
                                         at1000=reason(final[code])))
            if triggered:
                for name in ("possible", "previous"):
                    for code in correct:
                        rank = orders[name][side].index(code)+1
                        if rank > 10:
                            misses.append(dict(day=row.day, side=side, method=name, code=code,
                                               rank=rank, previous=previous[code], ref=final[code]["ref"],
                                               p0933=early[code]["close"], p1000=final[code]["close"]))
    return pd.DataFrame(scores), pd.DataFrame(loads), pd.DataFrame(failures), pd.DataFrame(misses)


def summarize(scores, loads):
    active = scores[scores.triggered.eq(1)]
    require(len(scores) == 1680*4 and len(active) == 47*4 and len(loads) == 840*4, "session count")
    require(scores.day.nunique() == loads.day.nunique() == 840 and active.day.nunique() == 47,
            "daily alignment")
    require(not scores.duplicated(["day", "side", "method"]).any(), "duplicate")
    require(not loads.duplicated(["day", "method"]).any(), "duplicate workload")
    base = active[active.method.eq("original")]
    require(base.outside.sum() == 6 and base.missed.sum() == 4 and base.depth.max() == 17, "V254 mismatch")
    parts = [("trigger", active), ("both", scores)]
    parts.extend((side, active[active.side.eq(side)]) for side in SIDES)
    parts.extend((year, active[active.day.str.startswith(year)]) for year in sorted(set(active.day.str[:4])))
    result = []
    for label, part in parts:
        panel = part.pivot(index=["day", "side"], columns="method", values="exact")
        require(not panel.isna().any().any() and set(panel.columns) == set(METHODS), "unpaired rows")
        for method in METHODS:
            x = part[part.method.eq(method)]
            delta = panel[method] - panel.previous
            result.append(dict(scope=label, method=method, rounds=len(x), exact=x.exact.sum(), hits=x.hits.sum(),
                               misses10=x.outside.sum(), incomplete10=x.missed.sum(), deepest=x.depth.max(),
                               mean_depth=round(x.depth.mean(), 3), gained_vs_prev=int(delta.gt(0).sum()),
                               lost_vs_prev=int(delta.lt(0).sum())))
    return pd.DataFrame(result)


def run():
    require(__debug__, "historical audit requires assertions")
    q = strategy()
    OUT.mkdir(exist_ok=True, parents=True)
    require(q.STOCKS == sorted(pd.read_csv(HERE / "original105.csv", dtype=str).code), "wrong universe")
    require(q.stamp("20261229", 3).endswith("093300") and q.stamp("20261229", 30).endswith("100000"),
            "wrong minute labels")
    checked = market_cache(q.STOCKS, OUT)
    dates = checked[1]
    require(len(checked[0]) == 106 and len(dates) == 1437 and dates[0] == pd.Timestamp("2020-09-01")
            and dates[-1] == pd.Timestamp("2026-08-06"), "coverage changed")
    print("verified", len(checked[0]), "symbols", dates[0], dates[-1], flush=True)
    market = assemble_pool("original", q.STOCKS, checked[0], dates)
    log = get(folder("original", "strict", 2, 10), "minutes")
    require(len(log) == 1105 and log.day.iloc[0] == "2022-01-04" and log.day.iloc[-1] == "2026-07-28",
            "unexpected evaluation days")
    frames = review(q, market, log)
    scores = frames[0]
    loads = frames[1]
    summary = summarize(scores, loads)
    work = loads.groupby("method")[["both5", "both10"]].agg(["sum", "mean", "max"]).round(3)
    work.columns = ["_".join(c) for c in work.columns]
    rounds = scores[scores.triggered.eq(1)]
    for name, data in [("scores", scores), ("loads", loads), ("exceptions", frames[2]), ("summary", summary),
                       ("work", work.reset_index()), ("rounds", rounds), ("misses", frames[3])]:
        data.to_csv(OUT / (name+".csv"), index=False)
    print(summary.head(8).to_string(index=False))
    print(work)
    print("exceptions", len(frames[2]))


if __name__ == "__main__":
    run()
