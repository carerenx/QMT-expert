# -*- coding: utf-8 -*-
# V293.md。十点报价格点与前五资格的离线核算。入口 check_prices293.py、review_prices293.py。
from fractions import Fraction
import math


def exact(x):
    return Fraction(str(x))


def grid(x, scale):
    value = exact(x)*scale
    tick = round(value)
    assert tick > 0 and abs(value-tick) <= Fraction(1, 10**8), (x, scale)
    return tick


def band(ref):
    cents = exact(ref)*100
    assert cents > 0
    return max(301, math.floor(cents*907/1000)+1), min(8999, math.ceil(cents*1093/1000)-1)


def bounds(q):
    x = grid(q["price"], 100)
    low = grid(q["low"], 100)
    high = grid(q["high"], 100)
    assert low <= x <= high and q["volume"] >= 0
    valid = band(q["ref"])
    return x, low, high, valid[0], valid[1]


def price_ok(x, ref):
    return 300 < x < 9000 and abs(Fraction(x, 100)/exact(ref)-1) < Fraction(93, 1000)


def nearest(x, first, last):
    if first > last:
        return []
    if x < first:
        return [first]
    if x > last:
        return [last]
    return [first-1, last+1]


def evaluate(prices):
    fixed = {}
    always = {}
    possible = {}
    changes = {}
    for code, q in prices.items():
        x, low, high, first, last = bounds(q)
        live = q["volume"] > 0
        inside = first <= x <= last
        fixed[code] = live and inside
        always[code] = live and first <= low <= high <= last
        possible[code] = live and max(low, first) <= min(high, last)
        # Independent exact comparison of the observed price and the whole interval.
        assert inside == price_ok(x, q["ref"])
        assert always[code] == (live and price_ok(low, q["ref"]) and price_ok(high, q["ref"]))
        center = min(high, max(low, min(8999, max(301, round(exact(q["ref"])*100)))))
        assert possible[code] == (live and any(price_ok(v, q["ref"]) for v in (low, high, center)))
        assert not always[code] or fixed[code]
        assert not fixed[code] or possible[code]
        if not live:
            continue
        candidates = sorted(nearest(x, first, last), key=lambda p: (abs(p-x), p))
        for p in candidates:
            assert price_ok(p, q["ref"]) != inside
            adjacent = p-1 if p > x else p+1
            assert price_ok(adjacent, q["ref"]) == inside
        feasible = [p for p in candidates if low <= p <= high]
        assert bool(feasible) == (always[code] != possible[code])
        if candidates:
            changes[code] = dict(code=code, cents=x, nearest=candidates[0], distance=abs(candidates[0]-x),
                                 in_range=feasible[0] if feasible else None)
    return dict(fixed=fixed, always=always, possible=possible, changes=changes)


def picks(order, flags):
    return [c for c in order if flags[c]][:5]


def ranking(order, status):
    normal = picks(order, status["fixed"])
    assert len(normal) == 5
    depth = order.index(normal[-1])+1
    relevant = order[:depth]
    critical = []
    for c in relevant:
        if c not in status["changes"]:
            continue
        after = picks(order, dict(status["fixed"], **{c: not status["fixed"][c]}))
        assert after != normal
        critical.append(dict(status["changes"][c], rank=order.index(c)+1, held_out=c in normal,
                             replacement=next((v for v in after if v not in normal), "")))
    assert critical
    critical.sort(key=lambda x: (x["distance"], x["rank"]))
    movable = [e for e in critical if e["in_range"] is not None]
    optimistic = picks(order, status["possible"])
    pessimistic = picks(order, status["always"])
    assert bool(movable) == (optimistic != normal or pessimistic != normal)
    return dict(names=normal, depth=depth, critical=critical, movable=movable)


def cut_points(ref, bars):
    ratios = [exact(b[0])/exact(b[1]) for b in bars]
    assert len(ratios) == 20 and all(x > 0 for x in ratios)
    return (exact(ref)*Fraction(96, 100)/math.prod(ratios[-9:]),
            exact(ref)*Fraction(1025, 1000)/math.prod(ratios[-2:]))


def fund_mode(tick, cut):
    price = Fraction(tick, 1000)
    if price < cut[0]:
        return "dip"
    return "jump" if price > cut[1] else "cash"


def fund_result(price, low, high, cut):
    tick = grid(price, 1000)
    lo = grid(low, 1000)
    hi = grid(high, 1000)
    assert 0 < lo <= tick <= hi
    mode = fund_mode(tick, cut)
    last_dip = math.ceil(cut[0]*1000)-1
    first_jump = max(last_dip+1, math.floor(cut[1]*1000)+1)
    neighbors = [v for v in (last_dip, last_dip+1, first_jump-1, first_jump)
                 if v > 0 and fund_mode(v, cut) != mode]
    neighbors.sort(key=lambda v: (abs(v-tick), v))
    best = neighbors[0]
    in_range = [v for v in neighbors if lo <= v <= hi]
    assert fund_mode(best-1 if best > tick else best+1, cut) == mode
    assert bool(in_range) == (mode != fund_mode(lo, cut) or mode != fund_mode(hi, cut))
    assert (abs(tick-best) == 1) == (mode != fund_mode(tick-1, cut) or mode != fund_mode(tick+1, cut))
    return dict(mode=mode, fund_tick=tick, nearest_fund=best, fund_steps=abs(best-tick),
                fund_flip=in_range[0] if in_range else "", fund_alt=fund_mode(best, cut))
