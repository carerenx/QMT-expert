"""Independent audit of post-order sell limits. V243.md."""
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pandas as pd

from annual_path_core import RESULTS, START
from block_names_core import account
from block_reset_core import CAPITAL, CUTOFF
from exit_cap_core import CLEAR, CODE, DAYS, OPEN, OUT, read
from supplement_report_core import equal


def check_sales(m, row, orders, fills):
    sales = orders[(orders.code == CODE) & (orders.side == -1) & (orders.date <= CLEAR)]
    assert len(sales) and not sales.duplicated(["date", "minute"]).any()
    exits = fills[(fills.code == CODE) & (fills.qty < 0) & (fills.date <= CLEAR)]
    actual = {(r.date, r.start, r.minute): r for r in exits.itertuples()}
    assert len(actual) == len(exits)
    total = defaultdict(int)
    value = 0.
    cost = 0.
    j = m.codes.index(CODE)
    last = None
    held = 2800
    for r in sales.itertuples():
        d = r.date
        assert d in (*DAYS, CLEAR) and 0 < r.submit <= held and r.submit % 100 == 0
        assert last is None or (d, r.minute) > last
        i = m.days.get_loc(d)
        cap = 2800 if d == CLEAR else (row.quota if row.group in ("daily", "d"+d[-2:]) else 0)
        remaining = r.submit
        gross = 0.
        fees = 0.
        for t in range(r.minute, r.minute+11):
            if remaining == 0:
                break
            last = (d, t)
            bar = m.bars[i, t, j]
            high = bar[1]
            low = bar[2]
            volume = bar[4]
            amount = bar[5]
            if d != CLEAR:
                assert high == low and low > m.reference[i, j]*1.045
            assert 0 <= total[d] <= cap
            if volume <= 0 or amount <= 0 or low < r.limit-1e-9:
                continue
            if not low-.011 <= amount/volume <= high+.011:
                continue
            quantity = min(remaining, cap-total[d], int(volume*.01)//100*100)
            if not quantity:
                continue
            leg = actual.pop((d, r.minute, t))
            assert -leg.qty == quantity and leg.price == low and leg.detail == t+2
            remaining -= quantity
            held -= quantity
            total[d] += quantity
            gross += low*quantity
            fees += leg.fee
            equal(fees, max(5., gross*.0003)+gross*(.00152+m.sell_tax[i]))
        assert r.qty == remaining-r.submit
        equal(-r.qty*r.price, gross)
        equal(r.fee, fees)
        value += gross
        cost += fees
    assert held == 0 and not actual
    assert [total[d] for d in (*DAYS, CLEAR)] == [row.sold12, row.sold13, row.sold14, row.sold15]
    equal(cost, row.sale_fee)
    equal(value-cost, row.proceeds)


def history():
    frames = {}
    for key in ("minutes", "daily", "fills"):
        table = read(RESULTS / "original" / "strict", key)
        field = "date" if key == "fills" else "day"
        frames[key] = table.loc[table[field] < OPEN]
    return frames


def rebuild(m, row, prior):
    dest = OUT / row.group / str(row.quota)
    fills = read(dest, "fills")
    orders = read(dest, "orders")
    check_sales(m, row, orders, fills)
    daily = read(dest, "daily")
    equal(daily.loc[daily.day == CLEAR, "cash"].item(), row.clear)
    equal(daily.cash.iloc[-1], row.cash)
    equal(fills.fee.sum(), row.fees)
    assert len(orders) == row.orders and len(fills) == row.fills
    assert row.missing == daily.missing.sum() and row.stranded == daily.stranded.sum()
    frames = dict(fills=fills, daily=daily, minutes=read(dest, "minutes"))
    with TemporaryDirectory(dir=OUT) as tmp:
        for key, frame in frames.items():
            pd.concat([prior[key], frame], ignore_index=True).to_csv(Path(tmp) / (key+".csv"), index=False)
        item = SimpleNamespace(first=START, end=CUTOFF, days=1105, fills=len(prior["fills"])+row.fills,
                               cost=prior["fills"].fee.sum()+row.fees, pnl=row.cash-CAPITAL)
        records = account(m, Path(tmp), item, m.days.strftime("%Y-%m-%d").tolist())
    sequence = [(x.date, x.minute, x.code, x.side, x.submit, x.limit)
                for x in orders[orders.date > CLEAR].itertuples()]
    return {c: v["pnl"] for c, v in records.items()}, sequence


def first_change(left, right):
    # Align by session, submission minute, stock and side. An absent order stays absent.
    lo = {x[:4]: x for x in left}
    hi = {x[:4]: x for x in right}
    assert len(lo) == len(left) and len(hi) == len(right)
    for key in sorted(lo.keys() | hi.keys()):
        if lo.get(key) != hi.get(key):
            return lo.get(key), hi.get(key)
    return None, None


def explain(lower, higher, data):
    lo, seq_lo = data[lower.group, lower.quota]
    hi, seq_hi = data[higher.group, higher.quota]
    a, b = first_change(seq_lo, seq_hi)
    changes = {c: hi.get(c, 0.)-lo.get(c, 0.) for c in sorted(hi.keys() | lo.keys())}
    net = higher.cash-lower.cash
    initial = higher.clear-lower.clear
    equal(net, sum(changes.values()))
    equal(initial, higher.proceeds-lower.proceeds)
    if a is None and b is None:
        equal(net, initial)
    changes[CODE] -= initial
    equal(sum(changes.values()), net-initial)
    driver = max(changes, key=lambda c: abs(changes[c]))
    def render(item):
        return " ".join(map(str, item)) if item else ""
    return dict(group=lower.group, before=lower.quota, after=higher.quota, clear_delta=initial,
                final_delta=net, feedback=net-initial, left_order=render(a), right_order=render(b),
                main_code=driver if abs(changes[driver]) > 1e-6 else "", main_delta=changes[driver])
