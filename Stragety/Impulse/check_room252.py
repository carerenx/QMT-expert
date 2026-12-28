# -*- coding: utf-8 -*-
# 离线独立复核 python Stragety/Impulse/check_room252.py。先完成V252，见V252.md。
# 从当前限价逐分往上测原股数的含费成本，复核两席排序、重报变价和当日是否补足。
import pandas as pd

from execution_review_core import folder, get
from main_data import ROOT

OUT = ROOT/"v252"
KEYS = ["pool", "rule", "age", "rest"]
METHODS = ["two_clock", "two_price", "mixed"]


def cents(row):
    initial = round(row.limit*100)
    qty = int(row.possible)
    for price in range(initial, int(row.budget*100/qty)+2):
        gross = qty*price/100
        cost = gross+gross*.00152+max(5., gross*.0003)
        if cost > row.budget:
            return price
    raise AssertionError("missing first unaffordable price")


def verify_orders(group, orders):
    ordered = orders.loc[orders.side.eq(1)].sort_values(["date", "minute"])
    by_name = ordered.groupby(["date","code"])
    for r in group.itertuples():
        cut = cents(r)
        assert cut == r.first_cent and r.ticks == cut-round(r.limit*100)
        assert (cut/100 <= 1.095*r.reference+1e-9) == r.reachable
        attempts = by_name.get_group((r.day, r.code))
        assert attempts.qty.sum() == r.bought and r.short == (r.bought < r.possible)
        first = attempts.iloc[0]
        assert first.minute == r.first_order_minute and first.limit == r.first_order_limit
        assert first.qty == r.first_fill
        crossed = False
        if len(attempts) >= 2 and first.qty == 0:
            next_price = attempts.iloc[1].limit
            gross = next_price*r.possible
            crossed = gross*1.00152+max(5., gross*.0003) > r.budget
        assert crossed == r.crossed and (crossed and r.short) == r.repriced


def verify_ranks(data):
    for _, group in data.groupby(KEYS+["day"]):
        prices = group.sort_values(["reachable","change","code"], ascending=[False,True,True])
        volume = group.sort_values("clock")
        top = volume.code.iat[0]
        rest = prices.loc[prices.code.ne(top)].code.head(1)
        assert set(group.loc[group.mixed, "code"]) == {top, *rest}
        assert set(group.loc[group.two_clock, "code"]) == set(volume.code.head(2))
        assert set(group.loc[group.two_price, "code"]) == set(prices.code.head(2))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    data = get(OUT, "targets")
    base = get(ROOT/"v251", "targets")
    keys = KEYS+["day", "code"]
    pd.testing.assert_frame_equal(base.set_index(keys).sort_index(),
                                  data[base.columns].set_index(keys).sort_index(), check_exact=True)
    for key, group in data.groupby(KEYS):
        verify_orders(group, get(folder(*key), "orders"))
    verify_ranks(data)
    report = get(OUT, "results")
    assert len(report) == 72
    for row in report.itertuples():
        sample = data.loc[(data.pool == row.pool) & (data.period == row.period)]
        if row.exclude:
            sample = sample.loc[~sample.day.isin(["2025-09-01","2023-01-09"])]
        selected = sample.loc[sample[row.method]]
        assert row.checks == len(selected) and row.total == sample[row.label].sum()
        assert row.hits == selected[row.label].sum()
    print("checked", len(data), "prices and", data.groupby(KEYS+["day"]).ngroups, "batches")
    print(report.groupby(["exclude", "label", "method"])[["checks","total","hits"]].sum().to_string())
