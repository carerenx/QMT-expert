"""Price headroom at the first simulated budget snapshot. Not a price forecast. See V252.md."""
from decimal import Decimal
from fractions import Fraction
from math import floor, isfinite

import pandas as pd

BATCH = ["pool", "rule", "age", "rest", "day"]
METHODS = ["two_clock", "two_price", "mixed"]
KNOWN = ("2025-09-01", "2023-01-09")


def boundary(budget, limit, reference, quantity):
    if not all(isfinite(x) and x > 0 for x in (budget, limit, reference, quantity)):
        raise ValueError("invalid budget or price")
    if quantity % 100 or abs(round(limit*100)-limit*100) > 1e-6:
        raise ValueError("bad units")
    cents = round(limit*100)
    cap = floor(reference*109.5+1e-8)
    cash = Decimal(str(budget))
    gross = min(cash/Decimal("1.00182"), (cash-5)/Decimal("1.00152"))
    possible = int(gross/Decimal(cents))*100
    if possible != quantity or cents > cap:
        raise ValueError("incorrect snapshot quantity")
    first = int(gross*100/Decimal(possible))+1
    assert first > cents
    return dict(first_cent=first, cap_cent=cap, reachable=first <= cap,
                ticks=first-cents, change=(first-cents)/cents)


def choose(items):
    """Input is restricted to pre-order fields only, one entry per target."""
    assert 1 <= len(items) <= 5
    assert len({row.code for row in items}) == len(items)
    assert len({row.clock for row in items}) == len(items)
    by_volume = sorted(items, key=lambda r: r.clock)
    by_price = sorted(items, key=lambda r: (not r.reachable, Fraction(r.ticks, round(100*r.limit)), r.code))
    leader = by_volume[0].code
    others = [r for r in by_price if r.code != leader]
    return {r.code: dict(two_clock=r in by_volume[:2], two_price=r in by_price[:2],
                         mixed=r.code == leader or r in others[:1]) for r in items}


def rank_targets(frame):
    assert not frame.duplicated(BATCH+["code"]).any()
    choices = []
    for key, subset in frame.groupby(BATCH):
        meta = dict(zip(BATCH, key, strict=True))
        items = list(subset[["code", "clock", "reachable", "ticks", "limit"]].itertuples(index=False))
        for code, flags in choose(items).items():
            choices.append(dict(**meta, code=code, **flags))
    return frame.merge(pd.DataFrame(choices), on=BATCH+["code"], validate="one_to_one")


def summary(frame):
    rows = []
    for exclude in (False, True):
        sample = frame.loc[~frame.day.isin(KNOWN)] if exclude else frame
        for (pool, period), group in sample.groupby(["pool", "period"]):
            for label in ("short", "limited", "repriced"):
                events = group.loc[group[label]]
                count = group.groupby(BATCH).size().clip(upper=2).sum()
                for method in METHODS:
                    assert group[method].sum() == count
                    hits = events.loc[events[method]]
                    rows.append(dict(exclude=exclude, pool=pool, period=period, label=label, method=method,
                                     n=len(group), checks=count, total=len(events), hits=len(hits),
                                     missed=len(events)-len(hits), other=count-len(hits),
                                     distinct=len(events.drop_duplicates(["day","code"])),
                                     covered=len(hits.drop_duplicates(["day","code"]))))
    return pd.DataFrame(rows)
