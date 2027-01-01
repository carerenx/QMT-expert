# -*- coding: utf-8 -*-
# python Stragety/Impulse/paired_pool307.py。V307.md。使用V305和V306结果表及本机分钟缓存，不连接交易。
# 同日起始5万元，十点原排名前五、次五、等次数合格五股。急跌半仓12日、确认后追加，急涨全仓3日。
# 只做一轮，保留1%容量、价格限制、权益可卖日与应收。510300另作同期无费参照。
from collections import Counter
import csv
from hashlib import sha256
import math
import statistics

from check_native302 import markets, read
from listing_core import release
from main_data import ROOT
from paper_review296 import issue, quotes, settle
from review_native302 import cent_reserves
from single_exit306 import BASE, liquidate, mark, quote, rounded, worst


OUT = ROOT/"v307"
# New shares per hundred and first trading day. Issuer documents in V307.md.
ADDITIONS = {
    ("000538", "2022-05-05"): (40, "2022-05-05"),
    ("002179", "2022-06-13"): (40, "2022-06-13"),
    ("603288", "2022-04-29"): (10, "2022-05-05"),
    ("603501", "2022-07-28"): (35, "2022-07-29"),
}


def listing(code, day, factor, n, calendar):
    key = (code, day)
    if key not in ADDITIONS:
        return release(code, day, factor, n, calendar)
    value = ADDITIONS[key]
    assert factor == 1+value[0]/100 and n*value[0] % 100 == 0
    assert day <= value[1] and value[1] in calendar
    return value[1], n*value[0]//100


def write(name, rows):
    with (OUT/(name+".csv")).open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def ring(names, day, number):
    assert len(names) == len(set(names)) >= 5
    def key(c):
        return sha256(f"{day}/{number}/{c}".encode("ascii")).digest()
    shuffled = sorted(names, key=key)
    doubled = shuffled+shuffled[:4]
    return [doubled[i:i+5] for i in range(len(shuffled))]


def rank(m, i):
    assert i >= 20 and m.codes[0] == "510300"
    ratios = m.close[i-20:i]/m.reference[i-20:i]
    anchor = m.bars[i, 30, 0, 3]
    move = anchor/m.reference[i, 0]
    assert m.bars[i, 30, 0, 4] > 0
    dip = math.prod(ratios[-9:, 0])*move-1 < -.04
    assert dip or math.prod(ratios[-2:, 0])*move-1 > .025
    scores = {}
    for j, c in enumerate(m.codes):
        if not j:
            continue
        bar = m.bars[i, 30, j]
        if not (3 < bar[3] < 90 and bar[4] > 0 and abs(bar[3]/m.reference[i, j]-1) < .093):
            continue
        if statistics.median(m.amount.iloc[i-20:i, j]) < 1e8:
            continue
        values = ratios[:, j].tolist()
        scores[c] = (statistics.stdev(math.log(x) for x in values) if dip else math.prod(values[:10]))
    ranked = sorted(scores, key=lambda c: (-scores[c], c))
    assert len(ranked) >= 10
    return "dip" if dip else "jump", ranked


def confirm(m, i):
    # Called on the fourth morning. Use only the previous three closes and the initial 10:00.
    ten = m.bars[i-3, 30, 0, 3]
    return bool(m.close[i-3, 0]/ten*math.prod(m.close[i-2:i, 0]/m.reference[i-2:i, 0])-1 > 1e-12)


def fund(m, start, end, dip):
    assert end-start == (12 if dip else 3)
    assert all(v == 1 for v in m.split[start:end+1, 0])
    def price(i, label):
        bar = m.bars[i, label, 0]
        assert bar[3] > 0 and bar[4] > 0
        return float(bar[3])
    exit_price = price(end, 40)
    def leg(i):
        return (exit_price+sum(float(v) for v in m.div[i+1:end+1, 0]))/price(i, 41)-1
    if dip:
        return 50*(leg(start)+(leg(start+3) if confirm(m, start+3) else 0.))
    return 100*leg(start)


def purchase(m, i, index, s, a):
    assert len(set(s["targets"])) == 5 and set(a["pos"]) <= set(s["targets"])
    buyers = set(s["targets"])
    if not s["refill"]:
        buyers -= set(s["opening"])
    orders = a["orders"]
    books = {c: dict(side=1, status="unknown", error="offline") for c in s["targets"]}
    refs = {c: float(m.reference[i, index[c]]) for c in s["targets"]}
    for minute in range(41, 73):
        pending = [orders[k] for k in sorted(orders) if orders[k]["closed"] is None]
        if not pending and (minute > 60 or not buyers-set(a["exhausted"])):
            break
        label = minute-2
        data = {c: quote(m.bars[i, label, index[c]], ref) for c, ref in refs.items()}
        quotes(data, refs)
        for o in pending:
            if o["start"] <= label:
                settle(o, data[o["code"]], label, float(m.sell_tax[i]), a)
        if minute <= 60:
            issue(s, a, minute, dict(quotes=data, books=books), 41, buyers, cent_reserves)
    assert all(o["side"] == 1 and o["closed"] is not None and o["filled"] == o["final"]
               for o in orders.values())
    s.update(orders=orders, cash=a["cash"], positions=a["pos"], free=a["free"], done=True)
    return s


class Study:
    def __init__(self, m):
        self.m = m
        self.days = m.days.strftime("%Y%m%d").tolist()
        self.iso = m.days.strftime("%Y-%m-%d").tolist()
        self.index = {c: j for j, c in enumerate(m.codes)}
        self.calendar = {r["start"]: r for r in read("V305_rounds.csv") if r["kind"] == "reset"}
        self.details = {(r["start"], r["day"]): r for r in read("V306_timeline.csv")}
        self.held = {(r["start"], r["day"]): r for r in read("V305_timeline.csv") if r["kind"] == "reset"}
        self.checked = set()
        self.events = Counter()
        self.failures = []

    def open(self, i, previous):
        m = self.m
        day = self.days[i]
        cash = previous["cash"]
        pos = previous["positions"].copy()
        due = previous["due"].copy()
        locks = {c: v for c, v in previous["locks"].items() if v[0] > day}
        actions = {}
        for c, n in list(pos.items()):
            j = self.index[c]
            factor = float(m.split[i, j])
            dividend = float(m.div[i, j])*n
            ref = float(m.reference[i, j])
            if factor == 1 and not dividend:
                assert abs(ref-m.close[i-1, j]) < 1e-5
                continue
            first = day
            extra = 0
            if factor != 1:
                event = listing(c, self.iso[i], factor, n, self.iso)
                first = event[0].replace("-", "")
                extra = event[1]
                assert c not in locks and first >= day
                pos[c] += extra
                if first > day and extra:
                    locks[c] = [first, extra]
                self.events[c, day, first] += 1
            paid = self.days[i+5] if dividend else day
            if dividend:
                due[paid] = due.get(paid, 0.)+dividend
            actions[c] = [n, ref, extra, first, dividend, paid]
        for pay in sorted(list(due)):
            if pay <= day:
                cash += due.pop(pay)
        free = {c: n-locks.get(c, ["", 0])[1] for c, n in pos.items()}
        s = dict(day=day, mode="cash", targets=[], opening=pos.copy(), initial=cash,
                 due=due, locks=locks, actions=actions)
        a = dict(pos=pos, cash=cash, free=free, orders={}, budget=None, exhausted=[])
        return s, a

    def check(self, state, rec):
        key = (rec["start"], rec["day"])
        ref = self.details[key]
        assert key not in self.checked
        for field, value in rec.items():
            if field in ("start", "day", "phase"):
                assert value == ref[field]
            else:
                assert abs(float(ref[field])-value) < 1e-6, (key, field, ref[field], value)
        if rec["phase"] == "hold":
            stocks = " ".join(c+"="+str(n) for c, n in sorted(state["positions"].items()))
            assert stocks == self.held[key]["positions"]
            assert state["refill"] == bool(int(self.held[key]["refill"]))
        self.checked.add(key)

    def run_one(self, r, names, group, slot=0):
        start = r["start"]
        first = self.days.index(start)
        mode = r["mode"]
        dip = mode == "dip"
        length = 12 if dip else 3
        assert self.days[first+length] == r["expected"]
        confirmed = False
        state = dict(cash=BASE, positions={}, due={}, locks={})
        path = []
        for i in range(first, self.days.index("20260728")+1):
            self.current = i
            parts = self.open(i, state)
            offset = i-first
            if offset < length:
                if dip and offset == 3:
                    confirmed = confirm(self.m, i)
                parts[0].update(mode=mode, targets=names, refill=offset == 3 and confirmed,
                                exposure=.5 if dip and not confirmed else 1.)
                state = purchase(self.m, i, self.index, *parts)
                phase = "hold"
            else:
                state = liquidate(self.m, i, self.index, *parts)
                phase = "exit"
            rec = mark(self.m, i, self.index, state, start, phase)
            if group == "top":
                self.check(state, rec)
            path.append(rec)
            if offset >= length and not state["positions"] and not state["due"]:
                break
        if state["positions"] or state["due"] or state["locks"]:
            assert state["day"] == "20260728" and group != "top"
            self.failures.append(dict(start=start, mode=mode, group=group, slot=slot,
                                      names=" ".join(names), day=state["day"], code=" ".join(sorted(state["positions"])),
                                      stage="cutoff", suspect=" ".join(f"{k}/{v}" for k,v in sorted(state["due"].items()))))
            return None
        profit = state["cash"]-BASE
        assert abs(sum(d["sell"]-d["buy"]-d["fees"]+d["dividend"] for d in path)-profit) < 1e-6
        if group == "top":
            assert abs(profit-float(r["profit"])) < 1e-6 and r["settled"] == state["day"]
        return rounded(dict(start=start, mode=mode, qualified=r["qualified"], group=group,
                            slot=slot, names=" ".join(names), first=path[0]["stocks"],
                            invested=path[0]["buy"], refill=int(confirmed), end=state["day"],
                            days=len(path), fees=sum(d["fees"] for d in path), profit=profit,
                            pct=profit/BASE*100, close_dd=worst(path)*100))

    def control(self, r, names, group, slot=0):
        try:
            value = self.run_one(r, names, group, slot)
            return [value] if value else []
        except ValueError as err:
            reason = "申请用量额不符 "
            if not str(err).startswith(reason):
                raise
            code = str(err)[len(reason):]
            i = self.current
            j = self.index[code]
            observations = []
            holding = self.days[i] < r["expected"]
            for label in (range(39, 59) if holding else range(38, 98)):
                q = quote(self.m.bars[i, label, j], float(self.m.reference[i, j]))
                if q["outside"]:
                    observations.append(f"{label}/{q['low']}/{q['high']}/{q['volume']}/{q['amount']}")
            assert observations and code in names
            self.failures.append(dict(start=r["start"], mode=r["mode"], group=group, slot=slot,
                                      names=" ".join(names), day=self.days[i], code=code,
                                      stage="buy" if holding else "sell", suspect=" ".join(observations)))
            return []

    def run(self):
        rows = read("V306_rounds.csv")
        assert len(rows) == 47 and [r["start"] for r in rows] == list(self.calendar)
        plans = []
        for r in rows:
            day = r["start"]
            i = self.days.index(day)
            selection = rank(self.m, i)
            assert r["mode"] == selection[0]
            names = selection[1]
            assert names[:5] == self.calendar[day]["targets"].split()
            plans.append(dict(start=day, mode=r["mode"], eligible=len(names), ranking=" ".join(names),
                              etf=round(fund(self.m, i, self.days.index(r["expected"]), r["mode"] == "dip"), 8)))
        write("plans", plans)
        results = []
        for r, plan in zip(rows, plans, strict=True):
            names = plan["ranking"].split()
            results.append(self.run_one(r, names[:5], "top"))
            results.extend(self.control(r, names[5:10], "next"))
        assert self.checked == set(self.details)
        print("matched top", len(self.checked), "days", flush=True)
        for r, plan in zip(rows, plans, strict=True):
            names = plan["ranking"].split()
            for rep in (0, 1):
                baskets = ring(names, r["start"], rep)
                assert Counter(c for basket in baskets for c in basket) == dict.fromkeys(names, 5)
                for slot, basket in enumerate(baskets):
                    results.extend(self.control(r, basket, "ring"+str(rep), slot))
        assert len(results)+len(self.failures) == sum(2+2*x["eligible"] for x in plans)
        if self.failures:
            write("incomplete", self.failures)
        print("incomplete", len(self.failures))
        write("paths", results)
        print("paths", len(results), "listings", self.events)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True)
    Study(markets()[0]).run()
