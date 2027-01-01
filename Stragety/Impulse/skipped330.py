# -*- coding: utf-8 -*-
# python Stragety/Impulse/skipped330.py  离线反事实，见V330.md。无交易入口。
# 仅检查V312未参加的急涨日期，每次假设独立空仓可开新轮，3日后退出，V314八种执行条件。
from collections import Counter
from collections import defaultdict
from decimal import Decimal as D

import check_stress314 as check
from daily321 import ROOT
from daily321 import save
from late329 import load
from replay318 import Portfolio
from round329 import CAPITALS
from round329 import scenario
from round329 import ticket_rows
from starts329 import compute
import stress_round314 as st


OUT = ROOT/"v330"


def attribution(tickets, port, row):
    changes = defaultdict(int)
    reference = D(0)
    gross = D(0)
    fees = D(0)
    for ticket in tickets:
        i = port.days.index(ticket["day"])
        c = ticket["code"]
        j = port.index[c]
        qty = ticket["qty"]*ticket["side"]
        changes[c] += qty
        reference -= D(str(port.m.bars[i, 30, j, 3]))*qty
        gross -= D(str(ticket["price"]))*qty
        fees += D(str(ticket["fee"]))
    assert row["settled"] and all(q == 0 for q in changes.values())
    check.near(fees, row["fees"])
    check.near(gross-fees, row["net"])
    return dict(ten_gross=float(reference), execution=float(gross-reference), gross=float(gross),
                traded=" ".join(sorted(changes)))


def eligible_cases(signals, starts):
    entered = {r["first"] for r in starts if r["first"]}
    skipped = [r for r in starts if r["skipped"] and not r["first"]]
    opportunities = {r["day"]: r for r in signals if r["mode"] == "jump" and r["day"] not in entered}
    picks = Counter()
    for r in skipped:
        day = r["skipped"].split()[0]
        assert day in opportunities
        picks[day] += 1
    return opportunities, picks


def run():
    market = load()[0]
    signals = compute(market)
    port = Portfolio(market)
    marks = {c: dict(price=market.bars[:, :, j, 3], traded=market.bars[:, :, j, 4] > 0)
             for j, c in enumerate(market.codes)}
    selected = eligible_cases(signals[0], signals[1])
    summary = []
    trades = []
    sets = []
    for day, signal in selected[0].items():
        sets.append(set(signal["names"].split()))
        for capital in CAPITALS:
            for policy in st.PLAN:
                result = scenario(port, marks, signals[0], day, capital, policy)
                row = result[0]
                tickets = list(ticket_rows(row, result[1]))
                row.update(attribution(tickets, port, row), blocked_starts=selected[1][day], targets=signal["names"])
                summary.append({k: round(v, 8) if isinstance(v, float) else v for k, v in row.items()})
                trades.extend(tickets)
    save("cases", summary, OUT)
    save("trades", trades, OUT)
    print("common stocks", sorted(set.intersection(*sets)), "distinct dates", len(sets))
    for r in summary:
        if r["scenario"] in ("base", "joint"):
            print(*(r[k] for k in ("start", "end", "cash", "scenario", "first", "ten_gross",
                                    "gross", "fees", "net", "pct", "dd", "blocked_starts")))


if __name__ == "__main__":
    run()
