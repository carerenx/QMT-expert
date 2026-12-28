"""Offline review of settled one-day buy attempts. No account access. See V249.md."""
from collections import defaultdict
from math import fsum

from order_guard import guard, stock
from supplement_report_core import equal


def summarize(attempts):
    """One change in budget per session. Replacements may have a different size."""
    guard(bool(attempts), "missing buy orders")
    previous = -1
    filled = 0
    peak = 0
    canceled = 0
    for start, end, submit, actual in attempts:
        guard(all(type(x) is int for x in (start, end, submit, actual)), "invalid quantities or time")
        guard(previous <= start < end and start >= 0, "overlap or missing terminal")
        guard(0 <= actual <= submit and submit > 0 and submit % 100 == actual % 100 == 0,
              "unmatched or invalid buy")
        peak = max(peak, filled+submit)
        filled += actual
        canceled += submit-actual
        previous = end
    gap = peak-filled
    guard(0 <= gap <= canceled, "bad remaining shares")
    return dict(orders=len(attempts), initial=attempts[0][2], peak=peak, bought=filled,
                gap=gap, unfilled_sum=canceled, excess=canceled-gap)


def attempts_by_day(orders, fills, rest):
    """In the paired replay each order closes with a final total; validate the legs too."""
    guard(rest in (0, 10), "unsupported remainder window")
    group = defaultdict(list)
    for f in fills.itertuples():
        group[f.date, f.code, f.start].append(f)
    seen = set()
    result = defaultdict(list)
    for o in orders.itertuples():
        key = (o.date, o.code, o.minute)
        guard(stock(o.code) and o.side in (-1, 1) and key not in seen, "bad order key")
        seen.add(key)
        legs = group.pop(key, [])
        guard(len({f.minute for f in legs}) == len(legs), "duplicate minute fill")
        guard(all(o.minute <= f.minute <= o.minute+rest and f.detail == f.minute+2
                  and f.qty*o.side > 0 and f.price > 0 and f.fee >= 0 for f in legs), "invalid leg")
        guard(sum(f.qty for f in legs) == o.qty and 0 <= o.qty*o.side <= o.submit, "terminal mismatch")
        equal(fsum(f.fee for f in legs), o.fee)
        equal(fsum(f.price*f.qty for f in legs), o.price*o.qty)
        if o.side < 0:
            continue
        # Full orders close one bar after the final execution. Cancellations close at start+11.
        terminal = max(f.minute for f in legs)+1 if o.qty == o.submit else o.minute+11
        ready = max([terminal]+[f.detail for f in legs])
        result[o.date, o.code].append((o.minute, ready, o.submit, o.qty))
    guard(not group, "orphan execution")
    return {key: sorted(records) for key, records in result.items()}


def review_path(m, log, daily, orders, fills, rest):
    attempts = attempts_by_day(orders, fills, rest)
    by_day = defaultdict(list)
    for f in fills.itertuples():
        by_day[f.date].append(f)
    positions = {}
    summary = []
    assert log.index.equals(daily.index) and log.index.is_unique and log.index.is_monotonic_increasing
    for row in daily.itertuples():
        day = row.Index
        picks = log.at[day, "picks"].split()
        assert len(set(picks)) == len(picks) == row.targets
        i = m.days.get_loc(day)
        for code, n in positions.items():
            ratio = m.split[i, m.codes.index(code)]
            assert abs(round(n*ratio)-n*ratio) < 1e-6
            positions[code] = round(n*ratio)
        opening = positions.copy()
        for f in by_day.pop(day, []):
            assert (f.code in picks) == (f.qty > 0)
            positions[f.code] = positions.get(f.code, 0)+f.qty
            assert positions[f.code] >= 0
            if not positions[f.code]:
                del positions[f.code]
        assert len(set(picks)-positions.keys()) == row.missing
        assert len(positions.keys()-set(picks)) == row.stranded
        for code in picks:
            initial = opening.get(code, 0)
            held = positions.get(code, 0)
            buys = attempts.pop((day, code), [])
            if buys:
                stats = summarize(buys)
                assert not initial or log.at[day, "refill"] == 1
            else:
                stats = dict(orders=0, initial=0, peak=0, bought=0, gap=0, unfilled_sum=0, excess=0)
            assert initial+stats["bought"] == held
            summary.append(dict(day=day, code=code, opening=initial, held=held, **stats,
                                missed=int(held == 0), hidden=int(held > 0 and stats["gap"] > 0),
                                refill=log.at[day, "refill"], mode=log.at[day, "mode"],
                                attempts=" ".join(f"{t}/{n}/{b}" for t, end, n, b in buys)))
    assert not attempts and not positions and not by_day
    return summary
