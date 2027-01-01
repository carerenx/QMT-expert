# -*- coding: utf-8 -*-
# python Stragety/Impulse/seats329.py  核对V329原单轮首批预算，详见V329.md。只读。
# 按已结束第39根价量和持仓前资金检查两档本金能否买一手，保持原预算及2%缓冲。
from daily321 import save
from gap320 import native
from late329 import OUT
from late329 import load
from replay318 import Portfolio
from round329 import CAPITALS
from starts329 import compute
import stress_round314 as st


def seats(port, signal, capital, policy):
    q = native()
    i = port.days.index(signal["day"])
    names = signal["names"].split()
    assert len(set(names)) == 5
    exposure = .5 if signal["mode"] == "dip" else 1.
    data = {}
    for c in names:
        j = port.index[c]
        data[c] = st.quote(port.m.bars[i, 39, j], float(port.m.reference[i, j]))
        assert data[c]["volume"] > 0 and not data[c]["outside"]
    floors = policy.floors(data, names)
    state = dict(opening={}, positions={}, exposure=exposure, targets=names, refill=False)
    budget = st.allocation(state, dict(pos={}, cash=capital), data, set(names), policy.floors)
    if policy.name == "base":
        original = q.allocate(state, data, capital)
        assert all(abs(budget[c]-original[c]) < 1e-7 for c in names)
    for c in names:
        price = st.ceiling(data[c], 1)
        debit = policy.debit(price*100)
        yield dict(day=signal["day"], cash=capital, scenario=policy.name, code=c, exposure=exposure,
                   price=price, one_lot=round(debit, 8), reserve=floors[0][c], reserve_five=floors[1],
                   available=capital*exposure, budget=round(budget[c], 8), enough=int(debit <= budget[c]),
                   capacity=st.cap(data[c], 100, policy))


if __name__ == "__main__":
    m = load()[0]
    tested = compute(m)
    actual = {r["first"] for r in tested[1] if r["first"]}
    engine = Portfolio(m)
    rows = [r for s in tested[0] if s["day"] in actual for capital in CAPITALS
            for policy in st.PLAN if policy.name in ("base", "joint") for r in seats(engine, s, capital, policy)]
    save("seats", rows, OUT)
    print("verified", len(rows))
