"""Independent historical limit, timing and stock accounting checks. See V244.md."""
from collections import defaultdict
from math import ceil, floor
from types import SimpleNamespace

import pandas as pd

from annual_path_core import START
from block_names_core import account
from block_reset_core import CAPITAL, CUTOFF, settled
from main_data import ROOT
from supplement_report_core import equal

OUT = ROOT / "v244"


def folder(pool, rule, age, rest):
    return OUT / pool / rule / f"age{age}_rest{rest}"


def get(path, name):
    return pd.read_csv(path / (name+".csv"), dtype={"code": str}, keep_default_na=False,
                       float_precision="round_trip")


def limit_at(side, price, ref):
    if side == 1:
        return floor(min(ref*109.5, price*101)+1e-8)/100
    if side == -1:
        return ceil(max(ref*90.5, price*99)-1e-8)/100
    raise ValueError("invalid side")


def check_order(order, legs, m, age, rest, rule):
    assert age in (2, 3) and rest in (0, 10) and rule in ("strict", "sell")
    i = m.days.get_loc(order.date)
    j = m.codes.index(order.code)
    ref = m.reference[i, j]
    start = order.minute
    side = order.side
    quote = m.bars[i, start-age, j]
    assert 40 <= start < 100 and 0 < order.submit <= int(quote[4]*.01)
    equal(limit_at(side, quote[3], ref), order.limit)
    assert len({leg.minute for leg in legs}) == len(legs)
    expected = {leg.minute: leg for leg in legs}
    remaining = order.submit
    gross = 0.
    fees = 0.
    for t in range(start, start+rest+1):
        if not remaining:
            break
        bar = m.bars[i, t, j]
        high = bar[1]
        low = bar[2]
        volume = bar[4]
        amount = bar[5]
        if volume <= 0 or amount <= 0 or not low-.011 <= amount/volume <= high+.011:
            continue
        if low == high and abs(low/ref-1) > .045:
            if rule == "strict" or side > 0 or low <= ref:
                continue
        price = high if side > 0 else low
        if (price-order.limit)*side > 1e-9:
            continue
        cap = int(volume*.01)
        qty = remaining if remaining <= cap else 100*(cap//100)
        if qty == 0:
            continue
        leg = expected.pop(t)
        assert leg.qty == qty*side and leg.price == price and leg.detail == t+2
        remaining -= qty
        gross += price*qty
        fees += leg.fee
        tax = m.sell_tax[i] if side == -1 else 0.
        equal(fees, max(5., .0003*gross)+(.00152+tax)*gross)
    assert not expected and order.qty == side*(order.submit-remaining)
    equal(order.fee, fees)
    equal(abs(order.qty)*order.price, gross)


def verify(m, r, *, directory=None, first=START, sessions=1105, capital=CAPITAL):
    if directory is None:
        directory = folder(r.pool, r.rule, r.age, r.rest)
    trades = get(directory, "fills")
    orders = get(directory, "orders")
    log = get(directory, "minutes").set_index("day")
    daily = get(directory, "daily").set_index("day")
    assert log.index.equals(daily.index) and len(daily) == sessions and daily.index[0] == first
    assert settled(daily.iloc[-1]) and r.missing == daily.missing.sum() and r.stranded == daily.stranded.sum()
    assert log.pool.eq(r.pool).all() and log.flat_rule.eq(r.rule).all()
    assert len(orders) == r.orders == log.orders.sum() and len(trades) == r.fills == log.fills.sum()
    assert trades.start.lt(trades.minute).sum() == r.late and not orders.duplicated(["date", "minute", "code"]).any()
    equal(trades.fee.sum(), r.cost)
    equal(orders.fee.sum(), r.cost)
    equal((trades.price*trades.qty.abs()).sum(), r.amount)
    legs = defaultdict(list)
    for trade in trades.itertuples():
        legs[trade.date, trade.code, trade.start].append(trade)
    for order in orders.itertuples():
        check_order(order, legs.pop((order.date, order.code, order.minute), []), m, r.age, r.rest, r.rule)
    assert not legs
    meta = SimpleNamespace(first=first, end=CUTOFF, days=len(daily), fills=r.fills, cost=r.cost, pnl=r.cash-capital)
    account(m, directory, meta, m.days.strftime("%Y-%m-%d").tolist(), capital=capital)
    return daily, trades, orders


def compare(frame):
    pairs = []
    keys = ["pool", "rule", "age", "rest"]
    assert len(frame) == 16 and not frame.duplicated(keys).any()
    for (rule, age, rest), rows in frame.groupby(keys[1:]):
        sample = rows.set_index("pool")
        assert set(sample.index) == {"original", "turn7"}
        orig = sample.loc["original"]
        comp = sample.loc["turn7"]
        delta = orig.cash-comp.cash
        dd = orig.dd-comp.dd
        pairs.append(dict(rule=rule, age=age, rest=rest, original=orig.cash, turn7=comp.cash, delta=delta,
                          original_dd=orig.dd, turn7_dd=comp.dd, dd_delta=dd, both=delta>1e-6 and dd<=1e-10,
                          early_delta=orig.early-comp.early, recent_delta=orig.recent-comp.recent))
    return pd.DataFrame(pairs)
