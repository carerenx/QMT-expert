# -*- coding: utf-8 -*-
# 只读复核 python Stragety/Impulse/check_path242.py。先完成V242，见V242.md。
# 从逐笔成交独立重建七种连续账户，核实每年开头、跨年库存、目标、整段现金、费用和持仓明细。
from types import SimpleNamespace

import pandas as pd

from annual_additions_core import OUTPUT, YEARS
from annual_path_core import RESULTS, START, NAMES
from block_names_core import account
from block_reset_core import CAPITAL, CUTOFF, settled
from capital_core import BASE
from main_data import ROOT
from selection_core import assemble_pool, market_cache
from supplement_core import RULES
from supplement_report_core import equal


def read(path):
    return pd.read_csv(path, float_precision="round_trip", dtype={"code": str}, keep_default_na=False)


def audit(m, summary, plans, ref, names, calendar):
    name = summary.name
    rule = summary.rule
    dest = RESULTS / name / rule
    daily = read(dest / "daily.csv").set_index("day")
    log = read(dest / "minutes.csv").set_index("day")
    fills = read(dest / "fills.csv")
    orders = read(dest / "orders.csv")
    assert log.index.equals(daily.index) and log.index.tolist() == calendar
    assert len(orders) == summary.orders == log.orders.sum()
    assert len(fills) == summary.fills == log.fills.sum()
    equal(summary.cost, fills.fee.sum())
    equal(summary.cost, log.fees.sum())
    equal(summary.turnover, (fills.qty.abs()*fills.price).sum())
    equal(summary.cash, daily.iloc[-1].cash)
    assert settled(daily.iloc[-1])
    item = SimpleNamespace(first=START, end=CUTOFF, days=len(daily), fills=len(fills),
                           pnl=summary.cash-CAPITAL, cost=summary.cost)
    stock = account(m, dest, item, m.days.strftime("%Y-%m-%d").tolist())
    used = set()
    for year in YEARS:
        pool = names[name, year]
        year_trades = fills[fills.date.str.startswith(str(year))]
        assert set(year_trades.code) <= pool
        used.update(year_trades.code)
    assert used <= stock.keys()
    previous = None
    triggers = 0
    for day, entry in log.iterrows():
        year = int(day[:4])
        is_new = (entry["mode"], entry.left) in (("jump", 2), ("dip", 11))
        if is_new:
            rank = ref["original" if name == "original" else "turn7"][day]
            previous = [c for c in rank if c in names[name, year]][:5]
            triggers += 1
        if entry["mode"] == "cash":
            previous = []
        assert entry.picks.split() == previous
    assert triggers == 47
    years = []
    previous_nav = CAPITAL
    switches = 0
    for year in YEARS:
        days = daily[daily.index.str.startswith(str(year))]
        first = days.index[0]
        last = days.index[-1]
        switch = year > YEARS[0] and names[name, year] != names[name, year-1]
        if switch:
            old = daily.iloc[daily.index.get_loc(first)-1]
            assert settled(old)
            equal(old.cash, previous_nav)
            assert log.at[old.name, "mode"] == "cash"
            switches += 1
        if year == 2024:
            old = daily.iloc[daily.index.get_loc(first)-1]
            assert old.name == "2023-12-29" and old.targets == 5 and old.cash < old.nav
            assert log.at[old.name, "picks"] == log.at[first, "picks"]
            assert not switch and log.at[first, "left"] == 1
        years.append(dict(name=name, rule=rule, year=year, first=first, end=last, switch=switch,
                          opening=previous_nav, nav=days.nav.iloc[-1], cash=days.cash.iloc[-1],
                          gain=days.nav.iloc[-1]/previous_nav-1, missing=days.missing.sum(),
                          stranded=days.stranded.sum(), cost=log.loc[first:last].fees.sum()))
        previous_nav = days.nav.iloc[-1]
    segments = plans[(plans.name == name) & (plans.rule == rule)]
    assert len(segments) == switches+1
    prior = CAPITAL
    for segment in segments.itertuples():
        equal(segment.opening, prior)
        prior = daily.at[segment.end, "cash"]
        equal(segment.cash, prior)
        assert settled(daily.loc[segment.end])
    return years


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    summary = read(RESULTS / "summary.csv")
    plans = read(RESULTS / "seams.csv")
    assert set(zip(summary.name, summary.rule)) == {(n, r) for n in NAMES for r in RULES}
    assert len(summary) == 14
    selected = read(OUTPUT / "years.csv").query("rule=='strict'").set_index(["method", "year"])
    old = pd.read_csv(BASE / "members.csv", dtype=str)
    core = set(old.combined.dropna()) & set(old.turn7.dropna())
    assert len(core) == 98
    names = {}
    for year in YEARS:
        for name in NAMES:
            if name == "original":
                pool = set(old.original.dropna())
            elif name == "core98":
                pool = core
            else:
                pool = core | set(selected.at[(name, year), "picks"].split())
            names[name, year] = pool
    codes = set().union(*names.values())
    assert len(codes) == 144
    audit_dir = RESULTS / "independent"
    audit_dir.mkdir(exist_ok=True)
    cache, days = market_cache(codes, audit_dir)
    m = assemble_pool("union", sorted(codes), cache, days)
    calendar = days[(days >= START) & (days <= CUTOFF)].strftime("%Y-%m-%d").tolist()
    ref = {}
    for source in ("turn7", "original"):
        ref[source] = read(ROOT / "v168/checks" / source / "orders.csv").set_index("day").order.str.split().to_dict()
    reports = pd.DataFrame([y for row in summary.itertuples() for y in audit(m, row, plans, ref, names, calendar)])
    assert len(reports) == 70 and reports.switch.sum() == 4
    reports.to_csv(RESULTS / "years.csv", index=False)
    print("Rebuilt", len(summary), "accounts on", len(calendar), "sessions, verified 47 signals each")
    for rule in RULES:
        table = summary[summary.rule == rule].set_index("name")
        record = table.loc["history"]
        print(rule, "history cash difference", (record.cash-table.cash).round(2).to_dict())
        print("drawdown change from turn7", record.dd-table.loc["turn7", "dd"])
