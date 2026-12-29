# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_reserve260.py. Read-only historical comparison. See V260.md."""
from decimal import Decimal

import pandas as pd

from capital_core import BASE
from check_preopen255 import interval
from check_priority259 import SIDES, quotes
from check_qmt253 import strategy
from execution_review_core import folder, get
from main_data import ROOT
from observation_core import require
from selection_core import assemble_pool, market_cache

OUT = ROOT / "v260"
METHODS = ("original", "early", "possible_today", "reserve")


def flags(q):
    price = Decimal(str(q["close"]))
    ref = Decimal(str(q["ref"]))
    vol = Decimal(str(q["volume"]))
    require(price.is_finite() and ref.is_finite() and vol.is_finite() and price > 0 and ref > 0 and vol >= 0,
            "invalid price or volume")
    require(price*100 == int(price*100), "off-grid stock price")
    return 3 < price < 90 and vol > 0 and abs(price-ref)*1000 < ref*93


def lists(rank, qualified, possible):
    require(len(set(rank)) == len(rank) and qualified <= possible, "unexpected input")
    ranked = [c for c in rank if c in qualified]
    fallback = [c for c in rank if c not in qualified]
    feasible = [c for c in rank if c in possible]
    picks = ranked[:5]
    reserve = (picks + [c for c in feasible if c not in picks])[:10]
    return dict(original=rank[:10], early=(ranked + fallback)[:10],
                possible_today=feasible[:10], reserve=reserve)


def records(pool, q, m, log):
    require(len(log) == 1105 and log.day.iloc[0] == "2022-01-04" and log.day.iloc[-1] == "2026-07-28",
            "evaluation dates")
    require(list(m.codes) == q.CODES and log.pool.eq(pool).all(), "wrong pool")
    history = {c: list(zip(m.close[:, j].tolist(), m.reference[:, j].tolist(), m.amount.iloc[:, j].tolist()))
               for j, c in enumerate(m.codes)}
    dates = m.days.strftime("%Y%m%d").tolist()
    start = m.days.get_loc(log.iloc[0].day)
    state = None
    rows = []
    details = []
    for i, item in enumerate(log.itertuples(), start):
        day = dates[i]
        require(day == item.day.replace("-", "") and i >= 20, "calendar")
        prior = {c: history[c][i-20:i] for c in q.CODES}
        carry = bool(state and state["left"])
        if not carry:
            plan = q.watch_plan(day, dates[i-20:i], prior, m.reference[i, 0], state)
            early = quotes(m, i, 3)
            qualified = {c for c in q.STOCKS if flags(early[c])}
            possible = {c for c in q.STOCKS if interval(early[c]["ref"]) is not None}
            table = {s: lists(plan[s], qualified, possible) for s in SIDES}
            work = {k: len(set(table["dip"][k]) | set(table["jump"][k])) for k in METHODS}
        final = quotes(m, i, 30)
        state = q.new_day(state, day, dates[i-20:i], prior, final, {})
        require((state["mode"], state["left"], state["targets"]) == (item.mode, item.left, item.picks.split()),
                "different state " + item.day)
        if carry:
            continue
        eligible = {c for c in q.STOCKS if flags(final[c])}
        require(eligible <= possible, "actual eligible outside price bounds")
        for side in SIDES:
            five = [c for c in plan[side] if c in eligible][:5]
            fired = int(item.mode == side)
            require(len(five) == 5 and (not fired or five == state["targets"]), "wrong final selection")
            for method, names in table[side].items():
                require(len(set(names)) == len(names) <= 10, "duplicate or overflow")
                missed = [c for c in five if c not in names]
                rows.append(dict(pool=pool, day=item.day, side=side, triggered=fired, method=method,
                                 size=len(names), both=work[method], exact=int(names[:5] == five),
                                 missing=len(missed), first=" ".join(names[:5]), targets=" ".join(five),
                                 group=" ".join(names), outside=" ".join(missed)))
                for code in missed:
                    details.append(dict(pool=pool, day=item.day, side=side, triggered=fired, method=method,
                                        code=code, rank=plan[side].index(code)+1, ref=early[code]["ref"],
                                        p0933=early[code]["close"], v0933=early[code]["volume"],
                                        p1000=final[code]["close"], early_ok=int(code in qualified)))
    return pd.DataFrame(rows), pd.DataFrame(details)


def compare_previous(frame):
    baseline = get(ROOT / "v259", "scores")
    keys = ["day", "side", "method"]
    columns = ["triggered", "targets", "first", "exact", "outside"]
    expected = baseline[baseline.method.isin(["original", "early"])].set_index(keys)[columns]
    actual = frame[frame.method.isin(["original", "early"])].set_index(keys).copy()
    actual["outside"] = actual.missing
    pd.testing.assert_frame_equal(expected.sort_index(), actual[columns].sort_index(), check_dtype=False)


def summary(frame):
    require(len(frame) == 1680*4 and frame.day.nunique() == 840, "population")
    require(not frame.duplicated(["day", "side", "method"]).any(), "duplicate")
    active = frame[frame.triggered.eq(1)]
    require(len(active) == 47*4 and active.day.nunique() == 47, "signal days")
    parts = [("trigger", active), ("both", frame)]
    parts.extend((side, active[active.side.eq(side)]) for side in SIDES)
    for year in sorted(set(frame.day.str[:4])):
        parts.append((year, active[active.day.str.startswith(year)]))
        parts.append((year+"_both", frame[frame.day.str.startswith(year)]))
    result = []
    for scope, part in parts:
        panel = part.pivot(index=["day", "side"], columns="method", values="missing")
        require(not panel.isna().any().any() and set(panel.columns) == set(METHODS), "missing method")
        for name in METHODS:
            sample = part[part.method.eq(name)]
            union = sample.drop_duplicates("day").both
            result.append(dict(pool=sample.pool.iloc[0], scope=scope, method=name, rounds=len(sample),
                               exact=sample.exact.sum(), missing=sample.missing.sum(), incomplete=sample.missing.gt(0).sum(),
                               recovered=int(((panel.early > 0) & (panel[name] == 0)).sum()),
                               new_failure=int(((panel.early == 0) & (panel[name] > 0)).sum()),
                               min_size=sample["size"].min(), mean_union=round(union.mean(), 3), max_union=union.max()))
    return pd.DataFrame(result)


def run():
    require(__debug__, "require source audit")
    OUT.mkdir(exist_ok=True, parents=True)
    names = pd.read_csv(BASE/"members.csv", dtype=str)
    pools = {p: sorted(names[p].dropna()) for p in ("original", "turn7")}
    require(pools["original"] == strategy().STOCKS and all(len(set(v)) == len(v) == 105 for v in pools.values()),
            "membership mismatch")
    union = sorted(set(pools["original"]) | set(pools["turn7"]))
    checked = market_cache(union, OUT)
    dates = checked[1]
    require(len(checked[0]) == len(union)+1 and len(dates) == 1437 and dates[0] == pd.Timestamp("2020-09-01")
            and dates[-1] == pd.Timestamp("2026-08-06"), "coverage changed")
    print("verified", len(checked[0]), "symbols", dates[0], dates[-1], flush=True)
    summaries = []
    exceptions = []
    for pool, symbols in pools.items():
        q = strategy()
        q.STOCKS = symbols
        q.CODES = [q.ETF] + symbols
        market = assemble_pool(pool, symbols, checked[0], dates)
        log = get(folder(pool, "strict", 2, 10), "minutes")
        report = records(pool, q, market, log)
        frame = report[0]
        if pool == "original":
            compare_previous(frame)
        data = summary(frame)
        print(data.head(8).to_string(index=False), flush=True)
        summaries.append(data)
        exceptions.append(report[1])
        frame.to_csv(OUT/(pool+".csv"), index=False)
        del market
    pd.concat(summaries, ignore_index=True).to_csv(OUT/"summary.csv", index=False)
    pd.concat(exceptions, ignore_index=True).to_csv(OUT/"exceptions.csv", index=False)


if __name__ == "__main__":
    run()
