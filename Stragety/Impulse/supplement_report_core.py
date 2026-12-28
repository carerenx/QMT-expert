"""V239 paired contrasts. Cash is comparable only at the same fully settled boundary."""
from collections import defaultdict
import csv
from math import fsum, isclose

import pandas as pd

from block_reset_core import CAPITAL, CUTOFF, SPLIT
from supplement_core import FIRST, MAIN, OUT, RULES


def equal(left, right):
    assert isclose(left, right, abs_tol=1e-6, rel_tol=0.), (left, right)


def rows(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def account_check(row, universe, orders, output=OUT):
    base = output / row.pool / row.rule / row.label
    daily = rows(base / "daily.csv")
    log = rows(base / "minutes.csv")
    by_code = rows(base / "by_code.csv")
    legs = rows(base / "fills.csv")
    assert row.flat and not row.due and row.cash == row.equity
    assert len(daily) == row.days == len(log)
    assert log[0]["day"] == row.first and log[-1]["day"] == row.end
    assert [r["day"] for r in daily] == [r["day"] for r in log]
    assert row.fills == len(legs) == sum(int(r["fills"]) for r in log)
    assert row.orders == sum(int(r["orders"]) for r in log)
    assert row.missing == sum(int(r["missing"]) for r in daily)
    assert row.stranded == sum(int(r["stranded"]) for r in daily)
    assert all(float(daily[-1][k]) == 0 for k in ("due", "stranded", "missing", "targets"))
    equal(row.cash, float(daily[-1]["cash"]))
    equal(row.amount, fsum(abs(int(x["qty"])) * float(x["price"]) for x in legs))
    equal(row.cost, fsum(float(x["fee"]) for x in legs))
    equal(row.cost, fsum(float(x["fees"]) for x in log))
    hits = {}
    chosen = set()
    picks = ""
    for entry in log:
        day = entry["day"]
        if day in orders:
            eligible = [c for c in orders[day] if c in universe]
            assert len(set(eligible)) == len(eligible) >= 5
            picks = " ".join(eligible[:5])
            hits[day] = picks
        if entry["mode"] == "cash":
            picks = ""
        assert entry["picks"] == picks and entry["pool"] == row.pool and entry["flat_rule"] == row.rule
        chosen.update(picks.split())
    assert len(hits) == row.events
    assert {d["code"] for d in by_code} == chosen and len(chosen) == len(by_code)
    amounts = defaultdict(float)
    for leg in legs:
        amounts[leg["code"]] -= int(leg["qty"]) * float(leg["price"]) + float(leg["fee"])
    assert amounts.keys() <= chosen
    values = {}
    for record in by_code:
        c = record["code"]
        assert int(record["bought"]) + int(record["extra"]) == int(record["sold"])
        values[c] = amounts[c] + float(record["income"])
        equal(values[c], float(record["pnl"]))
    equal(fsum(values.values()), row.pnl)
    equal(row.cash - CAPITAL, row.pnl)
    return hits, values


def aligned(frame, needed, n=52):
    assert not frame.duplicated(["label", "pool"]).any() and frame.flat.all()
    assert frame.due.eq(0).all() and frame.cash.eq(frame.equity).all()
    assert set(frame.pool) == set(needed) and frame.rule.nunique() == 1
    assert frame["first"].equals(frame.label)
    for label, part in frame.groupby("label"):
        assert set(part.pool) == set(needed)
        assert part.end.nunique() == part.stage.nunique() == part.events.nunique() == 1
        stage = "early" if part.end.iloc[0] <= SPLIT else "recent"
        assert part.stage.iloc[0] == stage and (stage == "early" or label > SPLIT)
    wide = frame.pivot(index="label", columns="pool", values="cash").sort_index()
    assert len(wide) == n and not wide.isna().any().any()
    return wide


def contrast(delta):
    assert delta.index.is_unique and delta.notna().all()
    peak = delta.nlargest(3)
    early = delta.index <= SPLIT
    assert early.any() and (~early).any()
    early_net = delta[early].sum()
    recent_net = delta[~early].sum()
    net = delta.sum()
    without = delta.drop(peak.index).sum()
    positive = min(net, without, early_net, recent_net) > 1e-6
    return dict(net=net, early=early_net, recent=recent_net, wins=int((delta > 1e-6).sum()),
                losses=int((delta < -1e-6).sum()), best=peak.index[0], peak=peak.iloc[0],
                without_best=net-peak.iloc[0], without_three=without, passes=bool(positive))


def deltas(wide):
    core = wide.core98
    full = wide.turn7
    pair = wide.pair
    rest = wide.rest
    interaction = (full - rest) - (pair - core)
    return dict(pair=pair-core, rest=rest-core, turn7=full-core, pair_after_rest=full-rest,
                rest_after_pair=full-pair, interaction=interaction, over_combined=full-wide.combined,
                over_original=full-wide.original)


def continuous(table, ref):
    years = (pd.Timestamp(CUTOFF) - pd.Timestamp("2020-12-31")).days / 365.25
    records = []
    assert len(table) == len(MAIN) * 2
    assert set(table.pool) == set(MAIN)
    for r in table.itertuples():
        assert r.first == FIRST and r.end == CUTOFF and r.flat and r.rule in RULES
        records.append(dict(pool=r.pool, rule=r.rule, cash=r.cash, annual=(r.cash/CAPITAL)**(1/years)-1,
                            dd=r.dd, amount=r.amount, fees=r.cost, orders=r.orders, fills=r.fills,
                            missing=r.missing, stranded=r.stranded))
        if r.pool == "turn7":
            old = ref.loc[(r.pool, r.rule)]
            equal(old.cash, r.cash)
            equal(old.closed_dd, r.dd)
            equal(old.annual, records[-1]["annual"])
    return pd.DataFrame(records)
