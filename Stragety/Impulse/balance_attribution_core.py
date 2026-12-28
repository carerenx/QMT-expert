"""Historical attribution only. Both cash levels exclude the same entries. See V247.md."""
from collections import defaultdict
from math import fsum

import numpy as np
import pandas as pd

from block_reset_core import CAPITAL, settled
from supplement_report_core import equal

EPSILON = 1e-6


def common_blocks(ledgers):
    """End a segment only when every account has cleared positions and claims."""
    ref = ledgers[0].index
    assert ref.is_monotonic_increasing and ref.is_unique
    assert all(frame.index.equals(ref) for frame in ledgers)
    flat = [all(map(settled, rows)) for rows in zip(*(t.itertuples() for t in ledgers), strict=True)]
    assert flat[-1]
    groups = {}
    first = None
    for day, clear in zip(ref, flat, strict=True):
        if first is None:
            if clear:
                continue
            first = day
        groups[day] = first
        if clear:
            first = None
    return groups


def by_stock(m, daily, log, trades, groups, opening):
    """Rebuild each segment from fills plus dividends. Reject unmodelled share changes."""
    idx = {code: j for j, code in enumerate(m.codes)}
    calendar = dict(zip(m.days.strftime("%Y-%m-%d"), range(len(m.days)), strict=True))
    positions = defaultdict(int)
    items = {}
    legs = {d: list(frame.itertuples()) for d, frame in trades.groupby("date")}
    final = {first: d for d, first in groups.items()}
    prior = opening
    pnls = []
    for row in daily.itertuples():
        day = row.Index
        if day not in groups:
            assert settled(row) and day not in legs and not positions
            equal(prior, row.cash)
            continue
        start = groups[day]
        i = calendar[day]
        for code in log.at[day, "picks"].split():
            items.setdefault((start, code), dict(bought=0, sold=0, gross=0., fees=0., income=0.))
        for code, shares in positions.items():
            j = idx[code]
            assert m.split[i, j] == 1, "recheck stock entitlements before attribution"
            items[start, code]["income"] += shares*m.div[i, j]
        for leg in legs.pop(day, []):
            item = items[start, leg.code]
            item["gross"] -= leg.qty*leg.price
            item["fees"] += leg.fee
            item["bought" if leg.qty > 0 else "sold"] += abs(leg.qty)
            positions[leg.code] += leg.qty
            assert positions[leg.code] >= 0
            if not positions[leg.code]:
                del positions[leg.code]
        if day == final[start]:
            assert settled(row) and not positions
            nets = []
            for (first, code), entry in items.items():
                assert first == start and entry["bought"] == entry["sold"]
                net = entry["gross"] + entry["income"] - entry["fees"]
                nets.append(net)
                pnls.append(dict(first=first, end=day, code=code, **entry, net=net))
            equal(fsum(nets), row.cash-prior)
            prior = row.cash
            items.clear()
    assert not items and not legs and not positions
    equal(fsum(item["net"] for item in pnls), daily.iloc[-1].cash-opening)
    return pnls


def sign(values):
    return np.where(values > EPSILON, 1, np.where(values < -EPSILON, -1, 0))


def removal(gaps, cash):
    """Contribution subtraction, without reinvesting. The sign test uses unscaled cash."""
    assert cash > 0 and gaps.index.is_unique
    assert np.isfinite(gaps[["fixed", "higher"]]).all().all()
    out = gaps.copy()
    x = fsum(out.fixed)
    y = fsum(out.higher)
    out["after_fixed"] = x-out.fixed
    out["after_higher"] = y-out.higher
    out["scaled_change"] = out.higher*(CAPITAL/cash)-out.fixed
    out["reversal"] = sign(x)*sign(y) == -1
    out["still_opposite"] = sign(out.after_fixed)*sign(out.after_higher) == -1
    out["same_direction"] = (sign(out.after_fixed) == sign(x)) & (sign(out.after_higher) == sign(y))
    out["breaks"] = out.reversal & ~out.same_direction
    equal(fsum(out.scaled_change), y*CAPITAL/cash-x)
    return out
