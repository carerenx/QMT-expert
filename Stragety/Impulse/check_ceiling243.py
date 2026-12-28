# -*- coding: utf-8 -*-
# 离线核对 python Stragety/Impulse/check_ceiling243.py。须已跑V242与V243，见V243.md。
# 逐笔复算卖出额度、核对跨日现金和相邻一手差异。只读本地模拟，无交易接口。
import pandas as pd

from annual_path_core import RESULTS
from exit_cap_core import GROUPS, OUT, QUOTAS, load, read
from exit_review_core import explain, history, rebuild
from supplement_report_core import equal


def run():
    table = read(OUT, "cases")
    end = read(RESULTS, "summary")
    original = end[end.name == "original"].set_index("rule")
    other = end[end.name == "turn7"].cash
    assert len(other) == 2 and other.nunique() == 1
    assert len(table) == 116 and set(table.group) == set(GROUPS)
    reference = other.iloc[0]
    minimum = original.cash.min()
    maximum = original.cash.max()
    for entry in table.itertuples():
        if entry.quota == 0 or (entry.quota == 2800 and entry.group in ("daily", "d12")):
            row = original.loc["strict" if entry.quota == 0 else "sell"]
            equal(entry.cash, row.cash)
            equal(entry.dd, row.dd)
    m = load("independent")[0]
    prior = history()
    data = {(r.group, r.quota): rebuild(m, r, prior) for r in table.itertuples()}
    adjacent = []
    summary = []
    for group, rows in table.groupby("group"):
        assert tuple(rows.quota) == QUOTAS
        records = list(rows.itertuples())
        diffs = pd.DataFrame([explain(a, b, data) for a, b in zip(records[:-1], records[1:], strict=True)])
        adjacent.append(diffs)
        at_low = rows.loc[rows.cash.idxmin()]
        at_high = rows.loc[rows.cash.idxmax()]
        summary.append(dict(group=group, minimum=at_low.cash, min_cap=at_low.quota,
                            maximum=at_high.cash, max_cap=at_high.quota, min_vs_turn7=at_low.cash-reference,
                            below=(rows.cash < minimum-1e-6).sum(), above=(rows.cash > maximum+1e-6).sum(),
                            fail=(rows.cash <= reference+1e-6).sum(), clear_up=(diffs.clear_delta > 1e-6).sum(),
                            final_up=(diffs.final_delta > 1e-6).sum(), max_up=diffs.final_delta.max(),
                            max_feedback=diffs.feedback.abs().max(), changed=(diffs.left_order != diffs.right_order).sum(),
                            dd_min=rows.dd.min(), dd_max=rows.dd.max(), tail_dd_max=rows.tail_dd.max()))
    pairs = pd.concat(adjacent, ignore_index=True)
    result = pd.DataFrame(summary)
    assert len(pairs) == 112
    pairs.to_csv(OUT / "adjacent.csv", index=False)
    result.to_csv(OUT / "summary.csv", index=False)
    print(result.round(5).to_string(index=False))
    print(pairs.nlargest(3, "final_delta").round(2).to_string(index=False))
    print("Distinct daily executions", len(table.drop_duplicates(["sold12","sold13","sold14","sold15"])))
    print("Distinct cash", table.cash.round(6).nunique())


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    run()
