"""V240. Group only identical ordered targets within one independent settled block."""
from itertools import combinations
from math import comb, factorial

import numpy as np
import pandas as pd

from block_reset_core import CUTOFF, SPLIT, base_for
from main_data import ROOT
from supplement_core import candidates
from supplement_report_core import equal

DEST = ROOT / "v240"


def choices():
    source = candidates()
    core = set(source["core98"])
    turnover = pd.read_csv(ROOT / "v239/members.csv", dtype=str)
    assert set(turnover) == set(source)
    for name, group in source.items():
        assert turnover[name].dropna().tolist() == group
    outside = sorted(set(source["turn7"])-core)
    groups = {}
    for mask in range(128):
        groups[mask] = core | {c for i, c in enumerate(outside) if mask & (1 << i)}
    assert len(set(map(frozenset, groups.values()))) == 128
    return groups, outside


def layout(groups):
    orders = pd.read_csv(ROOT / "v168/checks/turn7/orders.csv", index_col="day").order.str.split().to_dict()
    orders = {d: seq for d, seq in orders.items() if d <= CUTOFF}
    blocks = base_for("turn7", "strict")[1]
    assert list(orders) == [d for b in blocks.itertuples() for d in b.names.split()]
    records = []
    for b in blocks.itertuples():
        cache = {}
        for mask, group in groups.items():
            signature = tuple(" ".join([c for c in orders[d] if c in group][:5]) for d in b.names.split())
            assert len(signature) == b.events and all(len(set(t.split())) == 5 for t in signature)
            rep = cache.setdefault(signature, mask)
            records.append(dict(first=b.first, end=b.end, mask=mask, rep=rep, picks="|".join(signature)))
    result = pd.DataFrame(records)
    assert len(result) == 128 * 52 and not result.duplicated(["first", "mask"]).any()
    assert (result.rep <= result["mask"]).all()
    return result, orders


def margin(pnl, direct, names, rule):
    # Matrices are indexed by block, then by the exact subset mask.
    n = len(names)
    count = 1 << n
    assert len(set(names)) == n and pnl.index.is_unique and pnl.columns.tolist() == list(range(count))
    early = pnl.index <= SPLIT
    assert early.any() and (~early).any()
    values = pnl.to_numpy()
    assert np.isfinite(values).all()
    results = []
    weighted = []
    for i, code in enumerate(names):
        assert direct[code].index.equals(pnl.index) and direct[code].columns.equals(pnl.columns)
        actual = direct[code].to_numpy()
        assert np.isfinite(actual).all()
        bit = 1 << i
        changes = np.zeros(len(pnl))
        own = np.zeros(len(pnl))
        permutations = 0
        for base in range(count):
            if base & bit:
                continue
            expanded = base | bit
            delta = values[:, expanded] - values[:, base]
            assert (actual[:, base] == 0).all()
            stock = actual[:, expanded]
            k = base.bit_count()
            paths = factorial(k) * factorial(n-1-k)
            weight = paths / factorial(n)
            equal(weight, 1 / (n * comb(n-1, k)))
            changes += weight * delta
            own += weight * stock
            permutations += paths
            results.append(dict(rule=rule, code=code, base=base, size=k, paths=paths,
                                net=delta.sum(), direct=stock.sum(), other=(delta-stock).sum(),
                                early=delta[early].sum(), recent=delta[~early].sum(),
                                without_three=np.sort(delta)[:-3].sum()))
        assert permutations == factorial(n)
        for date, value, stock in zip(pnl.index, changes, own, strict=True):
            weighted.append(dict(rule=rule, code=code, first=date, net=value, direct=stock, other=value-stock))
    detail = pd.DataFrame(weighted)
    total = detail.groupby("first").net.sum().reindex(pnl.index)
    np.testing.assert_allclose(total, pnl.iloc[:, -1] - pnl.iloc[:, 0], atol=1e-6, rtol=0)
    return pd.DataFrame(results), detail
