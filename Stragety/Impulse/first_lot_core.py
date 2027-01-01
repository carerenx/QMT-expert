# -*- coding: utf-8 -*-
"""空仓独立首批核算，见V303.md。仅本地算术，不作申报。"""
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR

D = Decimal
HALF = D(".5")
TOL = D(".000001")


def money(v):
    x = D(str(v))
    if not x.is_finite() or x < 0:
        raise ValueError("invalid number")
    return x


def cents(v):
    return int((v*100).to_integral_value(rounding=ROUND_CEILING))


def cost(gross):
    return gross*D("1.00152")+max(D(5), gross*D(".0003"))


def requirements(side, quotes, ceiling=False):
    if side not in ("dip", "jump") or len(quotes) != 5:
        raise ValueError("need five distinct stocks and a side")
    exposure = HALF if side == "dip" else D(1)
    terms = {}
    for c in sorted(quotes):
        q = quotes[c]
        ref = money(q["ref"])
        close = money(q["close"])
        volume = money(q["volume"])
        if min(ref, close) <= 0 or int(volume) != volume:
            raise ValueError("bad reference, close or volume "+c)
        price = ref*D("109.5")
        if not ceiling:
            price = min(price, close*101)
        limit = price.to_integral_value(rounding=ROUND_FLOOR)
        if limit <= 0:
            raise ValueError("zero limit")
        lot = cost(limit)
        floor = (lot*102+TOL).to_integral_value(rounding=ROUND_CEILING)/100
        terms[c] = dict(limit=limit, lot=lot, floor=floor, volume=volume,
                        capacity=int(volume//10000), outside=bool(q.get("outside")))
    peak = max(t["lot"] for t in terms.values())
    equity = peak*4
    simple = peak*5/exposure
    buffered = sum(t["floor"] for t in terms.values())/exposure
    reserve = all(t["volume"] > 0 for t in terms.values()) and buffered < simple
    branch = buffered if reserve else simple
    driver = "cap" if equity > branch else "reserve" if reserve else "equal"
    bound = max(branch, equity)
    return dict(terms=terms, total=cents(bound), bound=bound, branch=driver, exposure=exposure,
                cap=cents(equity), equal=cents(simple), reserve=cents(buffered),
                thin=[c for c, t in terms.items() if not t["capacity"]],
                invalid=[c for c, t in terms.items() if t["outside"]])


def allocate(spec, cash_cents):
    if type(cash_cents) is not int or cash_cents < 0:
        raise ValueError("cash must be nonnegative integer cents")
    cash = D(cash_cents)/100
    left = cash*spec["exposure"]
    terms = spec["terms"]
    names = sorted(terms, key=lambda c: (-terms[c]["floor"], c))
    budgets = dict.fromkeys(names, left/5)
    if all(t["volume"] > 0 for t in terms.values()) and sum(t["floor"] for t in terms.values()) <= left:
        for i, c in enumerate(names):
            budgets[c] = max(terms[c]["floor"], left/(5-i))
            left -= budgets[c]
    shares = {}
    for c in names:
        t = terms[c]
        budget = min(budgets[c], cash/4)
        # Search integer lots directly to check the formula separately.
        lo = 0
        hi = min(t["capacity"], int(budget//t["limit"]))+1
        while lo+1 < hi:
            mid = (lo+hi)//2
            if cost(t["limit"]*mid) <= budget:
                lo = mid
            else:
                hi = mid
        shares[c] = lo*100
    return shares


def native(q, date, side, quotes, cash_cents):
    state = dict(day=date.replace("-", ""), mode=side, targets=list(quotes), opening={}, positions={},
                 last=39, halt="", budget=None, exhausted=[], orders={}, refill=False,
                 exposure=.5 if side == "dip" else 1., refs={c: v["ref"] for c, v in quotes.items()})
    orders = q.propose(state, 41, quotes, cash_cents/100., {})
    sizes = dict.fromkeys(quotes, 0)
    for o in orders:
        sizes[o["code"]] = o["qty"]
    return sizes, state["budget"]


def why(spec, cash_cents, budgets):
    floors = sum(float(t["floor"]) for t in spec["terms"].values())
    if (spec["branch"] == "reserve" and spec["reserve"] <= cash_cents and
            floors > cash_cents/100*float(spec["exposure"])):
        return "sum"
    if any(abs(float(t["lot"])-budgets[c]) < 1e-8 for c, t in spec["terms"].items()):
        return "quotient"
    return "other"
