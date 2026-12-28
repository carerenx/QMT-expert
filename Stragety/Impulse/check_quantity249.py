# -*- coding: utf-8 -*-
# 离线复核 python Stragety/Impulse/check_quantity249.py。先完成V249，见V249.md。
# 倒查同日后续逐笔买入，从每笔申报中扣除本笔和后续实际成交。直接逐日重建库存和缺席。
from collections import defaultdict
from math import floor

import pandas as pd

from execution_review_core import folder, get
from listing_core import LISTINGS
from main_data import ROOT

OUT = ROOT/"v249"


def inspect(path):
    orders = get(path, "orders")
    orders = orders.loc[orders.side == 1].sort_values(["date", "minute"])
    buys = defaultdict(list)
    for o in orders.itertuples():
        buys[o.date, o.code].append(o)
    fills = defaultdict(list)
    for t in get(path, "fills").itertuples():
        fills[t.date].append(t)
    positions = defaultdict(int)
    results = []
    for day in get(path, "minutes").itertuples():
        day_fills = fills.pop(day.day, [])
        for code, n in list(positions.items()):
            if (code, day.day) in LISTINGS:
                units = LISTINGS[code, day.day][0]
                positions[code] = floor(n*(10+units)/10)
        for code in day.picks.split():
            requests = buys.pop((day.day, code), [])
            legs = [t for t in day_fills if t.code == code]
            assert all(t.qty > 0 for t in legs)
            total = sum(t.qty for t in legs)
            unfilled = [o.submit-sum(t.qty for t in legs if t.minute >= o.minute) for o in requests]
            gap = max([0]+unfilled)
            held = positions.get(code, 0)+total
            results.append(dict(day=day.day, code=code, gap=gap, orders=len(requests),
                                bought=total, held=held, missed=int(not held), hidden=int(held > 0 and gap > 0),
                                unfilled_sum=sum(o.submit for o in requests)-total))
        for t in day_fills:
            positions[t.code] += t.qty
            assert positions[t.code] >= 0
            if not positions[t.code]:
                del positions[t.code]
    assert not positions and not buys and not fills
    return pd.DataFrame(results)


def confirm():
    controls = get(OUT, "controls")
    assert len(controls) == 24 and not controls.duplicated(["rule", "age", "rest", "provider"]).any()
    for r in controls.itertuples():
        base = ROOT/"v248"/"turn7"/r.rule/f"age{r.age}_rest{r.rest}"/r.provider
        for mode in ("control", "day"):
            panel = inspect(base/mode)
            focus = panel[(panel.code=="600176") & (panel.day==r.day)]
            assert len(focus) == 1
            for field in ("bought", "held", "gap", "unfilled_sum"):
                assert focus[field].iat[0] == getattr(r, mode+"_"+field)
        assert r.expected == r.control_bought-r.day_bought == (0 if r.provider == "fixed" else 100)
        assert r.passed == (r.day_gap-r.control_gap == r.expected)
    print("matched controls", controls.passed.sum(), "of", len(controls))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    confirm()
    panel = get(OUT, "targets")
    checked = 0
    for key, group in panel.groupby(["pool", "rule", "age", "rest"]):
        independent = inspect(folder(*key))
        pd.testing.assert_frame_equal(group[independent.columns].reset_index(drop=True), independent, check_exact=True)
        checked += 1
    assert checked == 16
    issues = panel[(panel.gap > 0) | (panel.missed == 1)].reset_index(drop=True)
    pd.testing.assert_frame_equal(get(OUT, "issues"), issues)
    flags = panel.loc[panel.hidden.eq(1)]
    dedup = flags.groupby(["pool", "day", "code"]).agg(cases=("gap", "size"), min_gap=("gap", "min"),
                  max_gap=("gap", "max"), min_open=("opening", "min"), max_open=("opening", "max"),
                  min_held=("held", "min"), max_held=("held", "max")).reset_index()
    dedup.to_csv(OUT/"dates.csv", index=False)
    print(dedup.to_string(index=False))
    print("verified rows", len(panel), "ordered", panel.orders.gt(0).sum(), "hidden", len(flags))
