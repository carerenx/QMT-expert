# -*- coding: utf-8 -*-
# python Stragety/Impulse/trace_impact294.py。先运行Impulse_v294_prices.py。详见V294.md。
# 只读模拟账户。按首日、12日目标期末、共同结清、全程末分段对照两次换股。无交易入口。
from collections import Counter
from types import SimpleNamespace

import numpy as np
import pandas as pd

from block_reset_core import settled
from capital_core import BASE
from execution_review_core import verify
from main_data import ROOT
from selection_core import assemble_pool, market_cache

OUT = ROOT / "v294"
PAIRS = (("base", "A"), ("base", "B"), ("A", "AB"), ("B", "AB"))
SOURCES = {"A": ("2025-04-07", "600588", "601633"), "B": ("2026-03-24", "601857", "600703")}


def read(rule, case, key):
    return pd.read_csv(OUT/rule/case/(key+".csv"), keep_default_na=False, dtype={"code": str},
                       float_precision="round_trip")


def by_date(frame):
    return {day: Counter(parts.drop(columns=["date"]).itertuples(index=False, name=None))
            for day, parts in frame.groupby("date")}


def ledger(rule, case):
    log = read(rule, case, "minutes").set_index("day")
    daily = read(rule, case, "daily").set_index("day")
    fills = read(rule, case, "fills")
    assert daily.index.equals(log.index) and daily.index.is_unique and daily.index.is_monotonic_increasing
    assert len(log) == 1105 and settled(daily.iloc[-1])
    np.testing.assert_allclose(log.fees.sum(), fills.fee.sum(), rtol=0, atol=1e-6)
    return dict(log=log, daily=daily, fills=fills, trades=by_date(fills),
                requests=by_date(read(rule, case, "orders")[["date", "minute", "code", "side", "submit", "limit"]]))


def leg(book, day, end, code):
    trades = book["fills"]
    f = trades[trades.date.between(day, end) & trades.code.eq(code)]
    buys = f.loc[f.qty.gt(0)]
    sales = f.loc[f.qty.lt(0)]
    assert buys.date.min() == day and buys.date.max() < sales.date.min() and f.qty.sum() == 0
    assert len(f) == len(buys) + len(sales)
    return dict(code=code, first_buy=buys.loc[buys.date.eq(day), "qty"].sum(), total_buy=buys.qty.sum(),
                last_sale=sales.date.max(), net=-(f.qty*f.price+f.fee).sum())


def compare(rule, before, after, books):
    old = books[before]
    new = books[after]
    label = (set(after)-set("" if before == "base" else before)).pop()
    source = SOURCES[label]
    day = source[0]
    diff = new["daily"].nav-old["daily"].nav
    i = diff.index.get_loc(day)
    assert settled(old["daily"].iloc[i-1]) and settled(new["daily"].iloc[i-1])
    pd.testing.assert_frame_equal(old["daily"].iloc[:i], new["daily"].iloc[:i], check_exact=True)
    changed = old["log"].picks.ne(new["log"].picks)
    assert list(diff.index[changed]) == list(diff.index[i:i+12])
    for d in diff.index[changed]:
        a = set(old["log"].at[d, "picks"].split())
        b = set(new["log"].at[d, "picks"].split())
        assert a-b == {source[1]} and b-a == {source[2]}
    flat = next(d for d in diff.index[i+12:]
                if settled(old["daily"].loc[d]) and settled(new["daily"].loc[d]))
    old_leg = leg(old, day, flat, source[1])
    new_leg = leg(new, day, flat, source[2])
    entry = dict(rule=rule, before=before, after=after, event=label, first=day, target_end=diff.index[i+11],
                 common_flat=flat, first_nav_delta=diff.iloc[i], target_end_delta=diff.iloc[i+11],
                 flat_delta=diff.loc[flat], later_delta=diff.iloc[-1]-diff.loc[flat], final_delta=diff.iloc[-1])
    entry.update({"old_"+k: v for k, v in old_leg.items()})
    entry.update({"new_"+k: v for k, v in new_leg.items()})
    entry["leg_delta"] = new_leg["net"]-old_leg["net"]
    entry["other_to_flat"] = diff.loc[flat]-entry["leg_delta"]
    for measure in ("trades", "requests"):
        dates = [d for d in diff.index if old[measure].get(d) != new[measure].get(d)]
        assert dates[0] == day
        later = [d for d in dates if d > flat]
        entry[measure+"_days"] = len(dates)
        entry[measure+"_post_flat"] = len(later)
        entry[measure+"_first_later"] = later[0] if later else ""
    return entry


def validate_all(paths):
    folder = OUT / "verification"
    folder.mkdir(exist_ok=True)
    codes = pd.read_csv(BASE / "members.csv", dtype=str).original.dropna().tolist()
    bundle = market_cache(codes, folder)
    market = assemble_pool("original", codes, bundle[0], bundle[1])
    assert len(bundle[0]) == 106 and len(bundle[1]) == 1437
    assert len(paths) == 8 and paths.index.is_unique
    for index, values in paths.iterrows():
        data = OUT / index[0] / index[1]
        trades = read(*index, "fills")
        metrics = SimpleNamespace(pool="original", rule=index[0], age=2, rest=10, cost=values.fee,
                                  late=trades.start.lt(trades.minute).sum(), cash=values.cash,
                                  amount=(trades.price*trades.qty.abs()).sum(), orders=values.orders,
                                  fills=values.fills, missing=values.missing, stranded=values.stranded)
        verify(market, metrics, directory=data)
    print("Independent minute checks", paths.orders.sum(), "orders", paths.fills.sum(), "fills", flush=True)
    return market


def after_settlement(market, book, flat):
    positions = Counter()
    income = Counter()
    legs = {day: f for day, f in book["fills"].groupby("date") if day > flat}
    for day in book["daily"].loc[flat:].index[1:]:
        i = market.days.get_loc(day)
        for code, qty in list(positions.items()):
            j = market.codes.index(code)
            income[day, code] += qty*float(market.div[i, j])
            positions[code] = int(qty*market.split[i, j]+1e-8)
        if day in legs:
            for row in legs[day].itertuples():
                positions[row.code] += row.qty
                assert positions[row.code] >= 0
                if not positions[row.code]:
                    del positions[row.code]
    assert not positions
    return income


def reconcile(market, row, books, details):
    before = row["before"]
    after = row["after"]
    assert len({r["day"] for r in details}) == row["trades_post_flat"]
    a = after_settlement(market, books[before], row["common_flat"])
    b = after_settlement(market, books[after], row["common_flat"])
    changes = {key: b[key]-a[key] for key in set(a) | set(b) if b[key] != a[key]}
    row["later_fills"] = sum(r["flow_delta"] for r in details)
    row["later_income"] = sum(changes.values())
    row["income_detail"] = " ".join(f"{d}/{c}/{v:.6f}" for (d, c), v in sorted(changes.items()))
    assert abs(row["later_fills"]+row["later_income"]-row["later_delta"]) < 1e-6


def changed_lots(rule, before, after, books, flat):
    old = books[before]
    new = books[after]
    assert old["log"].loc[flat:, "picks"].equals(new["log"].loc[flat:, "picks"])
    for day in new["daily"].index:
        if day <= flat or new["trades"].get(day) == old["trades"].get(day):
            continue
        a = old["trades"].get(day, Counter())
        b = new["trades"].get(day, Counter())
        for code in sorted({key[0] for key in (a-b) | (b-a)}):
            result = dict(rule=rule, before=before, after=after, day=day, code=code)
            for prefix, book in (("old", old), ("new", new)):
                trades = book["fills"]
                f = trades.loc[trades.date.eq(day) & trades.code.eq(code)]
                result[prefix+"_qty"] = f.qty.sum()
                result[prefix+"_fills"] = len(f)
                result[prefix+"_fee"] = f.fee.sum()
                result[prefix+"_cash_flow"] = -(f.qty*f.price+f.fee).sum()
            result["difference"] = result["new_qty"]-result["old_qty"]
            result["flow_delta"] = result["new_cash_flow"]-result["old_cash_flow"]
            yield result


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    paths = pd.read_csv(OUT/"paths.csv", float_precision="round_trip").set_index(["rule", "case"])
    market = validate_all(paths)
    lots = []
    impacts = []
    interactions = []
    for rule in ("strict", "sell"):
        books = {case: ledger(rule, case) for case in ("base", "A", "B", "AB")}
        for case, book in books.items():
            assert paths.loc[(rule, case), "cash"] == book["daily"].cash.iloc[-1]
        rows = [compare(rule, x, y, books) for x, y in PAIRS]
        impacts.extend(rows)
        for row in rows:
            details = list(changed_lots(rule, row["before"], row["after"], books, row["common_flat"]))
            reconcile(market, row, books, details)
            lots.extend(details)
        total = paths.loc[(rule, "AB"), "cash"]-paths.loc[(rule, "base"), "cash"]
        single = rows[0]["final_delta"] + rows[1]["final_delta"]
        np.testing.assert_allclose(total, [rows[0]["final_delta"]+rows[2]["final_delta"],
                                          rows[1]["final_delta"]+rows[3]["final_delta"]], rtol=0, atol=1e-6)
        interactions.append(dict(rule=rule, together=total, separate_sum=single, interaction=total-single))
    pd.DataFrame(lots).to_csv(OUT/"lots.csv", index=False)
    for name, rows in (("impacts", impacts), ("interaction", interactions)):
        frame = pd.DataFrame(rows)
        frame.to_csv(OUT/(name+".csv"), index=False, float_format="%.6f")
        print(frame.round(2).to_string(index=False))


if __name__ == "__main__":
    run()
