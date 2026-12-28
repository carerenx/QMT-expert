# -*- coding: utf-8 -*-
# 离线复核 python Stragety/Impulse/check_segments247.py。先完成V247，见V247.md。
# 从各段末现金独立核算48条路径，逐次实际排除记录后再求和，核实反转计数与最大单股贡献。
from math import fsum

import pandas as pd

from execution_review_core import get
from main_data import ROOT
from supplement_report_core import equal

OUT = ROOT / "v247"
SRC = ROOT / "v246"
KEY = ["rule", "age", "rest", "provider"]


def check(frame, row):
    assert len(frame) == row.n
    assert frame.opening.eq(row.opening).all()
    equal(fsum(frame.fixed), row.fixed)
    equal(fsum(frame.higher), row.higher)
    equal(fsum(frame.scaled_change), row.scaled_change)
    top = frame.loc[frame.scaled_change.abs().idxmax()]
    equal(top.scaled_change, row.top_change)
    assert top.code == row.top_code and top["first"] == row.top_first
    values = list(zip(frame.fixed, frame.higher, strict=True))
    for i, part in enumerate(frame.itertuples()):
        included = values[:i]+values[i+1:]
        x = fsum(a for a, b in included)
        y = fsum(b for a, b in included)
        equal(x, part.after_fixed)
        equal(y, part.after_higher)
        equal(part.scaled_change, 50000*part.higher/row.opening-part.fixed)
        assert part.reversal == row.reversal == (row.fixed*row.higher < 0)
        assert min(abs(x), abs(y), abs(row.fixed), abs(row.higher)) > 1e-6
        assert part.breaks == (row.reversal and (row.fixed*x < 0 or row.higher*y < 0))
        assert part.still_opposite == (x*y < 0)
    assert row.breaks == frame.breaks.sum() and row.opposite == frame.still_opposite.sum()


def cash_panel(accounts, blocks):
    amounts = {}
    for row in accounts.itertuples():
        root = SRC / row.pool / row.rule / f"age{row.age}_rest{row.rest}" / row.provider
        ledger = get(root, "daily").set_index("day")
        flow = ledger.cash.diff()
        equal(ledger.iloc[0].cash, row.opening)
        for first, end in blocks:
            amounts[row.rule, row.age, row.rest, row.provider, row.pool, first] = fsum(flow.loc[first:end])
        assert abs(ledger.iloc[-1].cash-row.cash) < 1e-6
    return amounts


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    frame = get(OUT, "removals")
    summary = get(OUT, "summary")
    parts = frame[frame.level == "segment"].copy()
    blocks = list(parts[["first", "end"]].drop_duplicates().itertuples(index=False, name=None))
    assert len(blocks) == 24 and all(a[1] < b[0] for a, b in zip(blocks, blocks[1:]))
    amounts = cash_panel(get(SRC, "accounts"), blocks)
    for row in parts.itertuples():
        for provider, value in (("fixed", row.fixed), (row.provider, row.higher)):
            key = (row.rule, row.age, row.rest, provider)
            equal(amounts[(*key, "turn7", row.first)]-amounts[(*key, "original", row.first)], value)
    assert len(summary) == 48 and not summary.duplicated(KEY+["level"]).any()
    grouped = frame.groupby(KEY+["level"])
    assert grouped.ngroups == len(summary)
    for item in summary.itertuples():
        check(grouped.get_group((item.rule, item.age, item.rest, item.provider, item.level)), item)
    parts["year"] = parts["first"].str[:4]
    assert parts.year.eq(parts.end.str[:4]).all()
    years = parts.groupby(KEY+["year"])[["fixed", "higher", "scaled_change"]].sum().reset_index()
    years.to_csv(OUT/"years.csv", index=False)
    focus = frame[(frame["first"]=="2026-06-09") & frame.code.isin(["", "600176"])]
    assert len(focus) == 32
    focus.to_csv(OUT/"focus.csv", index=False)
    print("verified", len(frame), "subtractions,", len(parts), "segment comparisons")
    print(focus.groupby(["level", "rest"])[["fixed", "higher", "scaled_change"]].agg(["min", "max"]).round(2))
