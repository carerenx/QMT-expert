# -*- coding: utf-8 -*-
# python Stragety/Impulse/single_exit306.py。V306.md。仅读V305首轮独立模拟及本机分钟缓存。
# 急跌12日、急涨3日后只卖不买。原容量1%、两分钟延后、余单10分钟，保留锁定与应收。
import csv
from hashlib import sha256
import json
from math import isclose
from zipfile import ZipFile

from check_native302 import markets, read
from listing_core import release
from main_data import ROOT
from paper_review296 import issue, quotes, same, settle
from review_native302 import examine, parse


OUT = ROOT/"v306"
PREV = ROOT/"v305"
BASE = 50000


def save(name, rows):
    with (OUT/(name+".csv")).open("w", encoding="utf8", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def quote(bar, ref):
    volume = float(bar[4])
    amount = float(bar[5])
    high = float(bar[1]) if volume else 0.
    low = float(bar[2]) if volume else 0.
    outside = bool(volume and not low-.011 <= amount/volume <= high+.011)
    return dict(close=float(bar[3]), low=low, high=high, volume=volume, amount=amount, ref=ref, outside=outside)


def morning(m, i, index, days, iso, old):
    day = days[i]
    assert old["day"] == days[i-1] and old["left"] == 0 and old["done"]
    cash = old["cash"]
    pos = old["positions"].copy()
    due = old["due"].copy()
    locks = {c: lock for c, lock in old["locks"].items() if lock[0] > day}
    actions = {}
    for c, n in list(pos.items()):
        j = index[c]
        factor = float(m.split[i, j])
        cashflow = float(m.div[i, j])*n
        ref = float(m.reference[i, j])
        if factor == 1 and not cashflow:
            assert abs(ref-m.close[i-1, j]) < 1e-5
            continue
        first = day
        extra = 0
        if factor != 1:
            event = release(c, iso[i], factor, n, iso)
            first = event[0].replace("-", "")
            extra = event[1]
            assert c not in locks and first >= day
            pos[c] += extra
            if first > day and extra:
                locks[c] = [first, extra]
        paid = days[i+5] if cashflow else day
        if cashflow:
            due[paid] = due.get(paid, 0.)+cashflow
        actions[c] = [n, ref, extra, first, cashflow, paid]
    for pay in sorted(list(due)):
        if pay <= day:
            cash += due.pop(pay)
    free = {c: n-locks.get(c, ["", 0])[1] for c, n in pos.items()}
    state = dict(day=day, mode="cash", targets=[], opening=pos.copy(), initial=cash, left=0,
                 due=due, locks=locks, actions=actions)
    account = dict(pos=pos, cash=cash, free=free, orders={}, budget=None, exhausted=[])
    return state, account


def liquidate(m, i, index, s, a):
    assert not s["targets"] and s["mode"] == "cash"
    refs = {c: float(m.reference[i, index[c]]) for c in s["opening"]}
    orders = a["orders"]
    books = {c: dict(side=-1, status="unknown", error="offline") for c in refs}
    for minute in range(40, 112):
        pending = [orders[k] for k in sorted(orders) if orders[k]["closed"] is None]
        if not pending and (minute > 99 or not a["pos"]):
            break
        label = minute-2
        data = {c: quote(m.bars[i, label, index[c]], ref) for c, ref in refs.items()}
        quotes(data, refs)
        for o in pending:
            if o["start"] <= label:
                settle(o, data[o["code"]], label, float(m.sell_tax[i]), a)
        if minute <= 99:
            issue(s, a, minute, dict(quotes=data, books=books), 60, set())
    assert all(o["closed"] is not None and o["side"] == -1 and o["final"] == o["filled"]
               for o in orders.values())
    s.update(orders=orders, cash=a["cash"], positions=a["pos"], free=a["free"], done=True)
    return s


def compare(s, natural):
    for k in ("day", "mode", "targets", "opening", "initial", "positions", "cash",
              "free", "due", "locks", "actions", "done"):
        same(s[k], natural[k], k)
    assert set(s["orders"]) == set(natural["orders"])
    for key, order in s["orders"].items():
        ref = natural["orders"][key]
        assert set(ref) == set(order)
        for field in order:
            if field != "price_check":
                same(order[field], ref[field], field)


def mark(m, i, index, s, start, phase):
    sell = 0.
    buy = 0.
    fees = 0.
    for o in s["orders"].values():
        fees += o["fees"]
        if o["side"] == -1:
            sell += o["gross"]
        else:
            buy += o["gross"]
    assert isclose(s["initial"]+sell-buy-fees, s["cash"], abs_tol=1e-6)
    market = sum(n*float(m.close[i, index[c]]) for c, n in s["positions"].items())
    received = sum(event[4] for event in s["actions"].values())
    due = sum(s["due"].values())
    return dict(start=start, day=s["day"], phase=phase, beginning=s["initial"], buy=buy,
                sell=sell, fees=fees, dividend=received, cash=s["cash"], value=market,
                due=due, nav=s["cash"]+market+due, stocks=len(s["positions"]),
                orders=len(s["orders"]), fills=sum(len(o["deals"]) for o in s["orders"].values()))


def worst(path):
    peak = BASE
    loss = 0.
    for r in path:
        peak = max(peak, r["nav"])
        loss = min(loss, r["nav"]/peak-1)
    return loss


def rounded(r):
    return {k: round(v, 8) if isinstance(v, float) else v for k, v in r.items()}


def result(r, path, length):
    first = path[length]
    last = path[-1]
    before = path[length-1]
    assert first["day"] == r["expected"] and before["day"] == r["period_end"]
    assert not last["stocks"] and not last["due"]
    flat = next(j for j in range(length, len(path)) if not path[j]["stocks"])
    paid = sum(d["fees"] for d in path)
    dividends = sum(d["dividend"] for d in path)
    trading = sum(d["sell"]-d["buy"] for d in path)
    assert isclose(BASE+trading+dividends-paid, last["cash"], abs_tol=1e-6)
    extra = float(r["end_cash"])-last["cash"]
    if r["obstacle"] != "next":
        assert abs(extra) <= 1e-6 and last["day"] == r["clear"] and path[flat]["day"] == r["flat"]
    return dict(start=r["start"], mode=r["mode"], qualified=int(r["qualified"]), period_end=before["day"],
                expected=first["day"], flat=path[flat]["day"], settled=last["day"], total_days=len(path),
                flat_extra=flat-length, clear_extra=len(path)-1-length, obstacle=r["obstacle"], overlap=r["overlap"],
                at_expiry=before["nav"], cash=last["cash"], change=last["cash"]-before["nav"],
                gross=trading, dividends=dividends, fees=paid, exit_fees=sum(d["fees"] for d in path[length:]),
                profit=last["cash"]-BASE, pct=(last["cash"]/BASE-1)*100, close_dd=worst(path)*100,
                rolling_cash=float(r["end_cash"]), rolling_end=r["clear"], rolling_minus_stop=extra)


def account_by_code(states, r):
    rows = []
    for c in states[0]["targets"]:
        orders = [o for s in states for o in s["orders"].values() if o["code"] == c]
        purchases = [o for o in orders if o["side"] > 0]
        sales = [o for o in orders if o["side"] < 0]
        bought = sum(o["filled"] for o in purchases)
        sold = sum(o["filled"] for o in sales)
        actions = [s["actions"][c] for s in states if c in s["actions"]]
        added = sum(a[2] for a in actions)
        assert bought+added == sold
        dividend = sum(a[4] for a in actions)
        fees = sum(o["fees"] for o in orders)
        cost = sum(o["gross"] for o in purchases)
        proceeds = sum(o["gross"] for o in sales)
        rows.append(rounded(dict(start=r["start"], mode=r["mode"], qualified=r["qualified"], code=c,
                                 bought=bought, added=added, sold=sold, gross_buy=cost, gross_sell=proceeds,
                                 dividends=dividend, fees=fees, net=proceeds-cost+dividend-fees)))
    for field, source in (("profit", "net"), ("dividends", "dividends"), ("fees", "fees")):
        assert isclose(sum(x[source] for x in rows), r[field], abs_tol=1e-6)
    return rows


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    m = markets()[0]
    days = m.days.strftime("%Y%m%d").tolist()
    iso = m.days.strftime("%Y-%m-%d").tolist()
    index = {c: j for j, c in enumerate(m.codes)}
    events = [r for r in read("V305_rounds.csv") if r["kind"] == "reset"]
    proof = json.loads((PREV/"proof.json").read_bytes())
    assert len(events) == 47 and [e["start"] for e in events] == list(proof)
    OUT.mkdir(exist_ok=True)
    rows = []
    timeline = []
    sales = []
    contributions = []
    verified = 0
    for r in events:
        start = r["start"]
        length = 12 if r["mode"] == "dip" else 3
        begin = days.index(start)
        previous = None
        natural_previous = None
        states = []
        path = []
        control = r["obstacle"] != "next"
        with ZipFile(PREV/(start+".zip")) as z:
            for i in range(begin, days.index("20260728")+1):
                day = days[i]
                offset = i-begin
                if offset < length or control:
                    raw = z.read(day+".json")
                    assert sha256(raw).hexdigest() == proof[start][offset]["digest"]
                    old_run = parse(raw)
                    assert old_run["day"] == day
                    examine(old_run, natural_previous)
                    natural_previous = old_run
                if offset < length:
                    current = old_run
                    assert current["left"] == length-1-offset and current["mode"] == r["mode"]
                    if not offset:
                        assert current["initial"] == BASE and not current["opening"]
                        assert int(current["clock"]["qualified"]) == int(r["qualified"])
                    phase = "hold"
                else:
                    opened = morning(m, i, index, days, iso, previous)
                    current = liquidate(m, i, index, *opened)
                    if control:
                        compare(current, old_run)
                        verified += 1
                    for o in current["orders"].values():
                        sales.append(rounded(dict(start=start, day=day, code=o["code"], minute=o["start"],
                                                  qty=o["qty"], limit=o["limit"], filled=o["filled"],
                                                  gross=o["gross"], fees=o["fees"], last=o["last_bar"],
                                                  deals=" ".join(k+"/"+str(v[0])+"/"+str(v[1])
                                                                 for k, v in o["deals"].items()))))
                    phase = "exit"
                path.append(mark(m, i, index, current, start, phase))
                states.append(current)
                previous = current
                if offset >= length and not current["positions"] and not current["due"]:
                    break
        rows.append(rounded(result(r, path, length)))
        contributions.extend(account_by_code(states, rows[-1]))
        timeline.extend(rounded(x) for x in path)
    save("rounds", rows)
    save("timeline", timeline)
    save("sells", sales)
    save("stocks", contributions)
    print("starts, days, exit orders, control days", len(rows), len(timeline), len(sales), verified)


if __name__ == "__main__":
    run()
