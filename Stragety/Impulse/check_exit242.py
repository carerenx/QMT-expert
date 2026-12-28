# -*- coding: utf-8 -*-
# 事后离线对账 python Stragety/Impulse/check_exit242.py。V242两套撮合差额，见V242.md。
# 审核一价分钟及002044模拟卖款，核对实际缓存量价，不能推断委托排队顺位或真实成交。
import pandas as pd

from annual_path_core import NAMES, RESULTS
from selection_core import market_cache
from supplement_report_core import equal

CODE = "002044"
BUY = "2026-01-07"
FIRST = "2026-01-12"
CLEAR = "2026-01-15"


def load(rule, key):
    return pd.read_csv(RESULTS / "original" / rule / (key+".csv"), dtype={"code": str},
                       keep_default_na=False, float_precision="round_trip")


def main():
    for name in set(NAMES) - {"original"}:
        base = RESULTS / name
        for f in ("daily.csv", "orders.csv", "fills.csv"):
            assert (base / "strict" / f).read_bytes() == (base / "sell" / f).read_bytes()
    directory = RESULTS / "exit"
    directory.mkdir(exist_ok=True)
    cache, dates = market_cache([CODE], directory)
    market = cache[CODE]
    strict = load("strict", "fills")
    sell = load("sell", "fills")
    for key in ("daily", "orders", "fills"):
        a = load("strict", key)
        b = load("sell", key)
        field = "day" if key == "daily" else "date"
        pd.testing.assert_frame_equal(a[a[field] < FIRST], b[b[field] < FIRST], check_exact=True)
    def control(data):
        keep = (data.date <= CLEAR) & ~((data.code == CODE) & (data.date >= FIRST))
        return data[keep].reset_index(drop=True)
    pd.testing.assert_frame_equal(control(strict), control(sell), check_exact=True)
    both = []
    figures = {}
    for rule, fills in (("strict", strict), ("sell", sell)):
        orders = load(rule, "orders")
        orders = orders[(orders.code == CODE) & orders.date.between(FIRST, CLEAR)]
        sample = fills[(fills.code == CODE) & fills.date.between(BUY, CLEAR)]
        entry = sample[sample.qty > 0]
        exits = sample[sample.qty < 0]
        assert entry.date.tolist() == [BUY] and entry.qty.item() == 2800 and entry.price.item() == 5.48
        assert exits.qty.sum() == -2800 and exits.date.eq(CLEAR if rule == "strict" else FIRST).all()
        assert orders.qty.sum() == exits.qty.sum()
        if rule == "strict":
            for day in (FIRST, "2026-01-13", "2026-01-14"):
                attempts = orders[orders.date == day]
                assert len(attempts) == 6 and attempts.qty.eq(0).all()
                i = dates.get_loc(day)
                bars = market["bars"][i, 40:110]
                assert bars[:, 1].max() == bars[:, 2].min() > market["reference"][i]*1.045
        for r in exits.itertuples():
            i = dates.get_loc(r.date)
            bar = market["bars"][i, r.minute]
            assert r.minute <= r.start+10 and 0 < -r.qty <= bar[4]*.01 and bar[2] <= r.price <= bar[1]
            if rule == "sell":
                assert bar[1] == bar[2] > market["reference"][i]*1.045
            else:
                assert bar[1] > bar[2]
            both.append(dict(rule=rule, date=r.date, minute=r.minute, reference=market["reference"][i],
                             high=bar[1], low=bar[2], volume=bar[4], qty=r.qty, price=r.price, fee=r.fee))
        daily = load(rule, "daily").set_index("day")
        assert daily.loc[CLEAR, ["targets", "stranded", "due"]].eq(0).all()
        assert daily.loc[FIRST:"2026-01-14", "stranded"].eq(int(rule == "strict")).all()
        proceeds = -(exits.price*exits.qty + exits.fee).sum()
        figures[rule] = [proceeds, daily.at[CLEAR, "cash"], daily.cash.iloc[-1]]
    delta = [x-y for x, y in zip(figures["strict"], figures["sell"], strict=True)]
    equal(delta[0], delta[1])
    pd.DataFrame(both).to_csv(RESULTS / "exit.csv", index=False)
    print("Net sale, settled cash, final cash", figures)
    print("Difference", delta, "subsequent change", delta[2]-delta[1])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    main()
