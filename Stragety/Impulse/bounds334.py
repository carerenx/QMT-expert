# -*- coding: utf-8 -*-
# python Stragety/Impulse/bounds334.py  V334.md。只在固定买卖日和数量下计算成交价格的宽松界。
# 原急涨3日和11月急跌12日。旧一分钟核对包络，新五分钟只作条件分析。无实盘入口。
from collections import Counter
import csv
from io import StringIO
from itertools import combinations
from math import fsum

from check_stress314 import audit
from paired_pool307 import rank, read
from ranges334 import FIRST, LAST, load, OUT, ROOT, sha_file, window
from reference331 import materials, save
from replay318 import Portfolio
from stress_round314 import PLAN, replay


def iso(day):
    return day[:4]+"-"+day[4:6]+"-"+day[6:]


def brackets(five, targets):
    tables = []
    equal = []
    for day, (period, candidates) in targets.items():
        scope = {}
        for c in candidates:
            buy = window(five[day, c], 1)
            sell = window(five[period[-1], c], -1)
            low = 100*(sell[0]/buy[1]-1)
            high = 100*(sell[1]/buy[0]-1)
            scope[c] = (low, high)
            tables.append(dict(start=day, end=period[-1], code=c, original=int(c in candidates[:5]),
                               buy_min=buy[0], buy_max=buy[1], sell_min=sell[0], sell_max=sell[1],
                               worst_pct=round(low, 6), best_pct=round(high, 6)))
        for omitted in reversed(candidates):
            names = [c for c in candidates if c != omitted]
            equal.append(dict(start=day, end=period[-1], original=int(names == candidates[:5]),
                              omitted=omitted, names=" ".join(names),
                              worst_pct=round(fsum(scope[c][0] for c in names)/5, 6),
                              best_pct=round(fsum(scope[c][1] for c in names)/5, 6)))
    return tables, equal


def calculate(five, orders, start, end, cash, scenario, source, income=0.):
    balance = Counter()
    late = set()
    position = Counter()
    best = income
    worst = income
    fees = 0.
    gross = income
    outside = 0
    for row in orders:
        c = row["code"]
        day = row["day"]
        side = int(row["side"])
        qty = int(row["qty"])
        price = float(row["price"])
        assert side in (1, -1) and qty > 0 and price > 0
        if day != (start if side == 1 else end):
            late.add(day)
        if side == 1:
            position[c] += qty
        balance[c] += qty*side
        low, high = window(five[day, c], side)
        if not low-1e-8 <= price <= high+1e-8:
            outside += 1
        worst += qty*(low if side == -1 else -high)
        best += qty*(high if side == -1 else -low)
        gross -= price*qty*side
        fees += float(row["fee"])
    if source != "old":
        assert all(q == 0 for q in balance.values())
    quantities = " ".join(f"{c}={position[c]}" for c in sorted(position))
    return dict(start=start, end=end, source=source, cash=cash, scenario=scenario, fills=len(orders),
                bought=quantities, other_dates=" ".join(sorted(late)), outside=outside,
                income=round(income, 6), gross=round(gross, 6), net=round(gross-fees, 6),
                worst=round(worst, 6), best=round(best, 6),
                low_pct=round(100*worst/cash, 6), high_pct=round(100*best/cash, 6))


def late(five, targets):
    path = ROOT/"dot_native_late_true_5m_rounds_20270102"/"orders_local.csv"
    blob = sha_file(path, "f9857b2fa1aff5fe814f930b837099058e47f6ace91d23069ae79f2b22215283")
    proxy = list(csv.DictReader(StringIO(blob.decode("utf-8-sig"))))
    recorded = read("V329_trades.csv")
    new = []
    for start, (period, names) in targets.items():
        for cash in (30000, 50000):
            for plan in ("base", "joint"):
                label = "normal" if plan == "base" else plan
                orders = [r for r in proxy if r["date"] == start and int(r["capital"]) == cash and r["scenario"] == label]
                assert all(r["code"] in names[:5] and r["day"] in period for r in orders)
                new.append(calculate(five, orders, start, period[-1], cash, plan, "5m_qty"))
                if start == LAST:
                    trades = [dict(r, day=iso(r["day"])) for r in recorded
                              if int(r["cash"]) == cash and r["scenario"] == plan]
                    row = calculate(five, trades, start, period[-1], cash, plan, "1m_qty")
                    check = next(r for r in read("V329_stress.csv") if int(r["cash"]) == cash and r["scenario"] == plan)
                    assert len(trades) == int(check["fills"]) and abs(row["net"]-float(check["net"])) < 1e-5
                    new.append(row)
    return new


def aggregate(bars):
    groups = {}
    for t in range(40, 111, 5):
        group = bars[t-4:t+1]
        traded = group[group[:, 4] > 0]
        if not len(traded):
            groups[t] = (0., 0., 0., 0., 0.)
        else:
            groups[t] = (traded[0, 0], traded[:, 1].max(), traded[:, 2].min(), traded[-1, 3], traded[:, 4].sum())
    return groups


def historical():
    markets, marks = materials(export=False)
    port = Portfolio(markets["net"])
    results = []
    previous = [r for r in read("V331_effects.csv") if r["kind"] == "single"
                and r["mode"] == "jump" and r["scenario"] in ("base", "joint")]
    assert len(previous) == 88
    for r in previous:
        day = r["start"]
        i = port.days.index(day)
        mode, names = rank(port.m, i)
        capital = int(r["cash"])
        assert mode == "jump"
        case = dict(start=day, mode=mode, names=" ".join(names[:5]), cents=capital*100)
        plan = next(p for p in PLAN if p.name == r["scenario"])
        row, tape = replay(port, marks, case, plan)
        audit(tape, row, case, port.m, port.days, port.iso, port.index)
        assert abs(row["net"]-float(r["new_net"])) < 1e-5
        five = {}
        orders = []
        income = 0.
        positions = Counter()
        for k, state in enumerate(tape):
            date = iso(state["day"])
            for code, action in state["actions"].items():
                income += action[4]
                positions[code] += action[2]
            for o in state["orders"].values():
                c = o["code"]
                j = port.index[c]
                if not o["deals"]:
                    continue
                five[date, c] = aggregate(port.m.bars[i+k, :, j])
                for t, (n, price, fee) in o["deals"].items():
                    assert (41 <= int(t) <= 70) if o["side"] == 1 else (40 <= int(t) <= 109)
                    positions[c] += o["side"]*n
                    bar = five[date, c][((int(t)+4)//5)*5]
                    assert bar[2] <= price <= bar[1]
                    orders.append(dict(day=date, code=c, side=o["side"], qty=n, price=price, fee=fee))
        assert all(n == 0 for n in positions.values())
        checked = calculate(five, orders, iso(day), port.iso[i+3], capital, plan.name, "old", income)
        assert checked["outside"] == 0 and checked["fills"] == row["fills"]
        assert checked["worst"] <= checked["gross"] <= checked["best"]
        assert abs(checked["net"]-row["net"]) < .00001
        results.append(checked)
    return results


def favorable(cash, prices):
    # Buy/sell in fen per share. A 100-share lot therefore costs buy yuan.
    # The separate 25% ceilings need not be jointly affordable: this is an upper bound.
    value = 0
    positions = []
    for c, (buy, sell) in sorted(prices.items()):
        limit = cash//(4*buy)
        if limit == 0:
            return None, ""
        lots = limit if sell > buy else 1
        value += (sell-buy)*lots
        positions.append(c+"="+str(lots*100))
    return value, " ".join(positions)


def sensitivity(targets, five):
    period, names = targets[FIRST]
    outcomes = []
    for length in (1, 3):
        levels = {}
        for c in names:
            low = min(window(five[day, c], 1)[0] for day in period[:length])
            top = window(five[period[-1], c], -1)[1]
            levels[c] = (round(100*low), round(100*top))
        for cash in (30000, 50000):
            for n in range(1, 6):
                for subset in combinations(names, n):
                    highest, position = favorable(cash, {c: levels[c] for c in subset})
                    outcomes.append(dict(start=FIRST, days=length, cash=cash, seats=n,
                                         from_original=int(names[-1] not in subset),
                                         names=" ".join(subset), feasible_per_stock=int(highest is not None),
                                         ceiling=highest, maximizing_qty=position))
    return outcomes


def upper_stock(high, buy, sell, cash, plan):
    # Prices in fen. For one lot the numeric amount in yuan equals the price in fen.
    # Omitting the reference-price cap can only increase the initial reserve.
    maximum_limit = high*101//100
    extra = 1520 if plan.name == "base" else 2520
    minimum = plan.minimum*1000000

    def fee(gross, stamp=0):
        return gross*(extra+stamp)+max(minimum, gross*300)

    reserve = ((maximum_limit*1000000+fee(maximum_limit))*102)//1000000+1
    slot = min(cash*25, max(cash*20, reserve))
    options = []
    for lots in range(1, slot//(100*buy)+1):
        entry = buy*lots
        exit_amount = sell*lots
        if entry*1000000+fee(entry) > slot*10000:
            continue
        value = (exit_amount-entry)*1000000-fee(entry)-fee(exit_amount, 500)
        actual = exit_amount-plan.costs(exit_amount, .0005)-plan.debit(entry)
        assert abs(actual-value/1000000) < 1e-7
        options.append((value, lots))
    if not options:
        return slot, None, 0
    value, lots = max(options)
    return slot, value, lots*100


def net_bounds(targets, five):
    period, names = targets[FIRST]
    summary = []
    details = []
    for cash in (30000, 50000):
        for plan in (PLAN[0], PLAN[-1]):
            options = {}
            for c in names:
                high = round(five[FIRST, c][40][1]*100)
                buy = round(window(five[FIRST, c], 1)[0]*100)
                sell = round(window(five[period[-1], c], -1)[1]*100)
                slot, value, qty = upper_stock(high, buy, sell, cash, plan)
                details.append(dict(start=FIRST, cash=cash, scenario=plan.name, code=c,
                                    max_slot=slot/100, max_net="" if value is None else value/1000000, qty=qty))
                if value is not None:
                    options[c] = value
            for n in range(1, 6):
                choices = list(combinations(options, n))
                if choices:
                    value, best = max((sum(options[c] for c in group), group) for group in choices)
                    summary.append(dict(start=FIRST, cash=cash, scenario=plan.name, seats=n, subsets=len(choices),
                                        upper_net=value/1000000, best_subset=" ".join(best)))
    return details, summary


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    targets, five = load()
    stocks, baskets = brackets(five, targets)
    save("stocks", stocks, OUT)
    save("baskets", baskets, OUT)
    save("cases", late(five, targets), OUT)
    save("partial", sensitivity(targets, five), OUT)
    details, summary = net_bounds(targets, five)
    save("costs", details, OUT)
    save("net", summary, OUT)
    old = historical()
    save("old", old, OUT)
    print("historical", len(old), "fills", sum(r["fills"] for r in old))


if __name__ == "__main__":
    run()
