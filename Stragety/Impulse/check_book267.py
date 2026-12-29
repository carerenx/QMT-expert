# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_book267.py. Synthetic books, historical limits. See V267.md."""
from datetime import datetime

import pandas as pd

from capital_core import BASE
from check_qmt253 import strategy
from execution_review_core import folder, get, verify
from main_data import ROOT
from selection_core import assemble_pool, market_cache


OUT = ROOT/"v267"
FIELDS = ["origin", "before", "open", "adverse"]


def synthetic(q, order, bar, ref, base, end):
    side = order.side
    quote = q.quote_from(dict(zip(("open", "high", "low", "close", "volume", "amount"), bar.tolist())), ref)
    ask = base if side > 0 else base+1
    bid = base if side < 0 else base-1
    tick = dict(timetag=end.strftime("%Y%m%d %H:%M:%S"), askPrice=[ask/100], bidPrice=[bid/100],
                askVol=[1], bidVol=[1], lastPrice=base/100, lastClose=ref, volume=quote["volume"]/100)
    result = q.book_rows({q.symbol(order.code): tick}, {order.code: quote}, end, side)[order.code]
    assert result["status"] == "ok" and result["source"] == ("ask" if side > 0 else "bid"), (
        order.date, order.code, result, ref, base)
    return result


def sample(q, m, log, day, book):
    i = m.days.get_loc(day)
    dates = m.days.strftime("%Y%m%d").tolist()
    quotes = {}
    history = {}
    for code in q.CODES:
        j = m.codes.index(code)
        history[code] = list(zip(m.close[i-20:i, j].tolist(), m.reference[i-20:i, j].tolist(),
                                 m.amount.iloc[i-20:i, j].tolist()))
        bar = m.bars[i, 30, j].tolist()
        quotes[code] = q.quote_from(dict(zip(("open", "high", "low", "close", "volume", "amount"), bar)),
                                    m.reference[i, j])
    state = q.new_day(None, dates[i], dates[i-20:i], history, quotes, {})
    assert state["mode"] == log.loc[day, "mode"] == "cash"
    assert set(book) == set(log.loc[m.days[i-1].strftime("%Y-%m-%d"), "picks"].split())
    state.update(snapshot=quotes, exit_watch=sorted(book), exit_read=dict(status="ok", book=book))
    html = q.result_page(state, history_only=True)
    note = "<h2>压力演示 · 盘口为模拟数据</h2><p>各股分别以当分钟最高成交价构造买一，时刻与时差均为模拟值。"
    note += "各自极值未必同时出现。没有真实买卖盘或拒单记录。</p>"
    assert "601138" in html and "-2 越界" in html
    (OUT/"example_20240220_book.html").write_text(html.replace("<body>", "<body>"+note), encoding="utf8")


def run():
    if not __debug__:
        raise RuntimeError("run without -O")
    OUT.mkdir(exist_ok=True, parents=True)
    q = strategy()
    assert q.MODE == "OBSERVE" and not q.ACCOUNT and not q.LIVE_CAPITAL
    assert q.STOCKS == pd.read_csv(BASE/"members.csv", dtype=str).original.dropna().tolist()
    cache = market_cache(q.STOCKS, OUT)
    assert len(cache[0]) == 106 and len(cache[1]) == 1437
    m = assemble_pool("original", q.STOCKS, cache[0], cache[1])
    row = get(ROOT/"v244", "risk").query("pool == 'original' and rule == 'strict' and age == 2 and rest == 10").iloc[0]
    orders = verify(m, row)[2]
    log = get(folder("original", "strict", 2, 10), "minutes").set_index("day")
    prices = get(ROOT/"v266", "prices").set_index(["day", "time", "code"])
    assert prices.index.is_unique and len(prices) == len(orders) == 554
    cases = {}
    subcent = []
    missing = []
    details = []
    for order in orders.itertuples():
        i = m.days.get_loc(order.date)
        j = m.codes.index(order.code)
        moment = datetime.strptime(q.stamp(order.date.replace("-", ""), order.minute-1), "%Y%m%d%H%M%S")
        key = (order.date, moment.strftime("%H:%M"), order.code)
        data = prices.loc[key]
        assert data.side == ("buy" if order.side == 1 else "sell")
        assert data.submit == order.submit and data.filled == abs(order.qty)
        bar = m.bars[i, order.minute-2, j]
        ref = m.reference[i, j]
        if abs(ref*100-round(ref*100)) >= 1e-6:
            subcent.append(key)
        before = m.bars[i, order.minute-1, j]
        during = m.bars[i, order.minute, j]
        bases = [bar[3], before[3], during[0], during[2 if order.side > 0 else 1]]
        assert min(bar[4], before[4], during[4]) > 0
        for field, price in zip(FIELDS, bases):
            base = int(round(price * 100))
            assert base == data[field]
            r = synthetic(q, order, bar, m.reference[i, j], base, moment)
            assert r["limit"] == data.limit == round(order.limit * 100) and r["base"] == base
            assert r["margin"] == data[field+"_margin"]
            assert r["edge"] == data.limit + order.side * data[field+"_margin"]
            if order.date == "2024-02-20" and field == "adverse" and order.side == -1:
                cases[order.code] = r
        targets = set(log.loc[order.date, "picks"].split())
        previous = set(log.loc[m.days[i-1].strftime("%Y-%m-%d"), "picks"].split())
        if order.side < 0:
            match = order.minute == 40 and order.code in previous-targets
            if order.minute == 40 and not match:
                missing.append(dict(day=order.date, code=order.code, submit=order.submit,
                                    filled=abs(order.qty), previous=" ".join(sorted(previous))))
        else:
            match = order.minute == 41 and order.code in targets
        details.append(dict(side=data.side, time=key[1], matches=int(match),
                            outside=int(data.adverse_margin < 0), boundary=int(data.adverse_margin == 0)))
    table = pd.DataFrame(details).groupby(["side", "time"], as_index=False).agg(
        orders=("matches", "size"), scope=("matches", "sum"), adverse_outside=("outside", "sum"),
        adverse_equal=("boundary", "sum"))
    table.to_csv(OUT/"coverage.csv", index=False)
    pd.DataFrame(missing).to_csv(OUT/"missing.csv", index=False)
    sample(q, m, log, "2024-02-20", cases)
    print(table.to_string(index=False))
    print("non-integer cents in reference", subcent)
    print("synthetic checks", len(orders)*len(FIELDS), "within observation times and lists", table.scope.sum())


if __name__ == "__main__":
    run()
