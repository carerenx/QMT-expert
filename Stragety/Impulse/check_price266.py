# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_price266.py. Offline price diagnostics only. See V266.md."""
from decimal import Decimal

import pandas as pd

from capital_core import BASE
from execution_review_core import get, verify
from main_data import ROOT
from selection_core import assemble_pool, market_cache


OUT = ROOT / "v266"
FIELDS = ["origin", "before", "one_tick", "open", "adverse"]


def cents(price):
    x = Decimal(str(price)) * 100
    if not x.is_finite() or x <= 0 or x != x.to_integral_value():
        raise ValueError("not an A-share price")
    return int(x)


def boundary(side, base):
    if type(base) is not int or base <= 0 or side not in (-1, 1):
        raise ValueError("bad direction or price")
    rounded = (base * (100 + 2 * side) + 50) // 100
    if side == 1:
        return max(base + 10, rounded)
    return max(1, min(base - 10, rounded))


def cushion(side, limit, base):
    return side * (boundary(side, base) - limit)


def threshold(side, limit):
    """Last allowed base in the direction that tightens the constraint, in cents."""
    lo = 1
    hi = 2 * limit + 10
    while lo < hi:
        mid = (lo + hi + (side == -1)) // 2
        ok = cushion(side, limit, mid) >= 0
        if side == 1:
            if ok:
                hi = mid
            else:
                lo = mid + 1
        elif ok:
            lo = mid
        else:
            hi = mid - 1
    assert cushion(side, limit, lo) >= 0
    assert (side == 1 and lo == 1) or cushion(side, limit, lo - side) < 0
    return lo


def proxies(side, origin, before, execution):
    if origin[4] <= 0:
        raise ValueError("no volume at quote")
    values = dict(origin=cents(origin[3]))
    if before[4] > 0:
        values["before"] = cents(before[3])
        values["one_tick"] = values["before"] + side
    if execution[4] > 0:
        values["open"] = cents(execution[0])
        values["adverse"] = cents(execution[2 if side == 1 else 1])
    return values


def audit(m, order):
    i = m.days.get_loc(order.date)
    j = m.codes.index(order.code)
    t = order.minute
    side = order.side
    limit = cents(order.limit)
    bars = m.bars[i, t-2:t+1, j]
    values = proxies(side, *bars)
    key = 570 + t - 1
    row = dict(day=order.date, time=f"{key//60:02d}:{key%60:02d}", code=order.code,
               side="buy" if side > 0 else "sell", submit=order.submit,
               filled=abs(order.qty), limit=limit, threshold=threshold(side, limit))
    for name in FIELDS:
        if name in values:
            base = values[name]
            row[name] = base
            row[name+"_margin"] = cushion(side, limit, base)
            assert (side * (base - row["threshold"]) >= 0) == (row[name+"_margin"] >= 0)
    return row


def summary(rows):
    output = []
    for label in ["all", "buy", "sell", *sorted(rows.day.str[:4].unique())]:
        if label == "all":
            part = rows
        elif label.isdigit():
            part = rows.loc[rows.day.str.startswith(label)]
        else:
            part = rows.loc[rows.side.eq(label)]
        line = dict(group=label, orders=len(part))
        for field in FIELDS:
            col = part[field+"_margin"]
            hits = part.loc[col.lt(0)]
            line[field+"_known"] = int(col.count())
            line[field+"_outside"] = len(hits)
            line[field+"_filled"] = int(hits.filled.gt(0).sum())
        output.append(line)
    return pd.DataFrame(output)


def run():
    if not __debug__:
        raise RuntimeError("run without -O")
    OUT.mkdir(parents=True, exist_ok=True)
    codes = pd.read_csv(BASE / "members.csv", dtype=str).original.dropna().tolist()
    assert len(codes) == 105 and all(c.startswith(("60", "00")) for c in codes)
    checked = market_cache(codes, OUT)
    dates = checked[1]
    assert len(checked[0]) == 106 and len(dates) == 1437
    assert str(dates[0].date()) == "2020-09-01" and str(dates[-1].date()) == "2026-08-06"
    print("checked", len(checked[0]), dates[0], dates[-1], flush=True)
    m = assemble_pool("original", codes, checked[0], dates)
    result = get(ROOT/"v244", "risk").query("pool == 'original' and rule == 'strict' and age == 2 and rest == 10")
    assert len(result) == 1
    verified = verify(m, result.iloc[0])
    assert len(verified[0]) == 1105 and len(verified[1]) == 560 and len(verified[2]) == 554
    frame = pd.DataFrame([audit(m, order) for order in verified[2].itertuples()]).convert_dtypes()
    table = summary(frame)
    margins = [name+"_margin" for name in FIELDS]
    # Retain the nearest pre-send example and boundary cases as well as breaches.
    odd = frame.loc[frame[margins].le(0).any(axis=1) | frame[margins].isna().any(axis=1)
                    | frame.before_margin.eq(frame.before_margin.min())]
    frame.to_csv(OUT/"prices.csv", index=False)
    odd.to_csv(OUT/"exceptions.csv", index=False)
    table.to_csv(OUT/"summary.csv", index=False)
    print(table.to_string(index=False))
    print("exceptions", len(odd))
    print(odd.head(12).to_string(index=False))


if __name__ == "__main__":
    run()
