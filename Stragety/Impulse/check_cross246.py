# -*- coding: utf-8 -*-
# 只读核对 python Stragety/Impulse/check_cross246.py。先跑V246，见V246.md。
# 按期初现金独立重建每条路径，以补七减原105分开核算跨年持仓和余额差，未结清时停止。
from types import SimpleNamespace

import pandas as pd

from block_reset_core import CAPITAL, CUTOFF, settled
from capital_core import BASE
from execution_review_core import folder, get, verify
from exit_review_core import first_change
from main_data import ROOT
from selection_core import assemble_pool, market_cache
from supplement_report_core import equal

OUT = ROOT / "v246"
FIRST = "2024-01-05"
FLAT = "2024-01-04"
POOLS = ("original", "turn7")


def inspect(m, r):
    src = folder(r.pool, r.rule, r.age, r.rest)
    root = OUT / src.relative_to(ROOT / "v244") / r.provider
    earlier = get(src, "daily").set_index("day")
    assert settled(earlier.loc[FLAT])
    equal(r.previous, earlier.at["2023-12-29", "nav"])
    equal(r.prior_cash, earlier.at[FLAT, "cash"])
    equal(r.inherited, earlier.at[CUTOFF, "cash"]/r.previous-1)
    if r.provider == "fixed":
        equal(r.opening, CAPITAL)
        last = get(ROOT / "v245" / src.relative_to(ROOT / "v244") / "2024", "daily").iloc[-1]
        equal(r.cash, last.cash)
    else:
        other = get(folder(r.provider, r.rule, r.age, r.rest), "daily").set_index("day")
        assert settled(other.loc[FLAT])
        equal(r.opening, other.at[FLAT, "cash"])
    trades = get(root, "fills")
    meta = SimpleNamespace(**r._asdict(), cost=r.fees, late=trades.minute.gt(trades.start).sum())
    daily, _, orders = verify(m, meta, directory=root, first=FIRST, sessions=618, capital=r.opening)
    equal(r.gain, daily.iloc[-1].cash/r.opening-1)
    assert daily.index[0] == FIRST and orders.date.min() == "2024-01-15"
    assert daily.cash.iloc[0] == r.opening
    if r.provider == r.pool:
        pd.testing.assert_frame_equal(daily, earlier.loc[FIRST:], check_exact=True)
    return [(x.date, x.minute, x.code, x.side, x.submit, x.limit) for x in orders.itertuples()]


def split(chunk):
    assert len(chunk) == 6 and not chunk.duplicated(["pool", "provider"]).any()
    a = chunk[chunk.pool == "original"].set_index("provider")
    b = chunk[chunk.pool == "turn7"].set_index("provider")
    assert set(a.index) == set(b.index) == {"original", "turn7", "fixed"}
    metrics = {}
    for label in ("fixed", *POOLS):
        equal(a.at[label, "opening"], b.at[label, "opening"])
        metrics["cash_"+label] = a.at[label, "opening"]
        metrics["delta_"+label] = b.at[label, "cash"]-a.at[label, "cash"]
        metrics["gap_"+label] = b.at[label, "gain"]-a.at[label, "gain"]
        metrics["dd_"+label] = b.at[label, "dd"]-a.at[label, "dd"]
        equal(metrics["gap_"+label], metrics["delta_"+label]/metrics["cash_"+label])
    actual = b.at["turn7", "inherited"]-a.at["original", "inherited"]
    clean = b.at["turn7", "gain"]-a.at["original", "gain"]
    swapped = b.at["original", "gain"]-a.at["turn7", "gain"]
    fixed = metrics["gap_fixed"]
    equal(clean+swapped, metrics["gap_turn7"]+metrics["gap_original"])
    delta = [metrics["delta_"+k] for k in ("fixed", *POOLS)]
    return dict(inherited=actual, after_clear=clean, swapped=swapped, old_position=actual-clean,
                balance=clean-fixed, stable=min(delta)>1e-6 or max(delta)<-1e-6, **metrics)


def format_order(x):
    return " ".join(map(str, x)) if x else ""


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    accounts = get(OUT, "accounts")
    prior = get(ROOT / "v245", "pairs").query("year==2024").set_index(["rule", "age", "rest"])
    assert len(accounts) == 48
    members = pd.read_csv(BASE / "members.csv", dtype=str)
    codes = sorted(set(members.turn7.dropna()) | set(members.original.dropna()))
    audit = OUT / "audit"
    audit.mkdir(exist_ok=True)
    cache, days = market_cache(codes, audit)
    m = assemble_pool("union", codes, cache, days)
    comparisons = []
    changes = []
    for key, chunk in accounts.groupby(["rule", "age", "rest"]):
        rule, age, rest = key
        orders = {(r.pool, r.provider): inspect(m, r) for r in chunk.itertuples()}
        for name in POOLS:
            for label in set(("fixed", *POOLS))- {name}:
                a, b = first_change(orders[name, name], orders[name, label])
                changes.append(dict(rule=rule, age=age, rest=rest, pool=name, against=label,
                                    own=format_order(a), alternate=format_order(b)))
        result = split(chunk)
        equal(result["inherited"], prior.loc[key, "prior_gap"])
        equal(result["gap_fixed"], prior.loc[key, "new_gap"])
        equal(result["gap_fixed"]+result["old_position"]+result["balance"], result["inherited"])
        comparisons.append(dict(rule=rule, age=age, rest=rest, **result))
    result = pd.DataFrame(comparisons)
    result.to_csv(OUT / "effects.csv", index=False)
    pd.DataFrame(changes).sort_values(["rule","age","rest","pool","against"]).to_csv(OUT / "first.csv", index=False)
    print(result.round(5).to_string(index=False))
