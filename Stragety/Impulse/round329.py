# -*- coding: utf-8 -*-
# python Stragety/Impulse/round329.py  同花顺已存档新时间离线复核，详见V329.md。
# V312原105与510300，启动计时确认后只参加首轮，急跌12日半仓第4日确认，急涨3日。
# 两档本金及V314所有压力。独立PAPER重启，结清只读复核。没有账户入口。
import json
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory

from check_bundle311 import command
from check_round312 import Round
from check_round312 import unpack
from check_stress314 import audit
from continuous315 import match
from daily321 import save
from late329 import OUT
from late329 import load
from pulse326 import HOLD
from replay318 import Portfolio
from replay318 import fingerprint
from starts329 import compute
import stress_round314 as st


CAPITALS = (30000, 50000)


def checked_grid(state, prices, index, nav):
    # Rebuild minute cash and shares independently, posting only actual mock fills.
    balance = state["initial"]
    shares = dict(state["opening"])
    events = {}
    for order in state["orders"].values():
        for label, deal in order["deals"].items():
            events.setdefault(int(label), []).append((order["code"], order["side"], deal))
    for minute in range(241):
        for c, side, fill in events.get(minute, []):
            qty = fill[0]*side
            shares[c] = shares.get(c, 0)+qty
            balance -= qty*fill[1]+fill[2]
            assert shares[c] >= 0
        value = fsum(shares[c]*prices[minute, index[c], 3] for c in shares)
        assert balance >= -1e-5 and abs(balance+value+fsum(state["due"].values())-nav[minute]) < 1e-5
    assert abs(balance-state["cash"]) < 1e-5


def scenario(port, marks, signals, start, capital, plan):
    m = port.m
    first = port.days.index(start)
    ref = signals[first-m.start]
    length = HOLD[ref["mode"]]
    targets = ref["names"].split()
    assert st.rank(m, first)[1][:5] == targets
    position = dict(positions={}, due={}, locks={}, cash=float(capital))
    confirmed = False
    tape = []
    grids = []
    for i in range(first, len(port.days)):
        assert m.available[i].all()
        offset = i-first
        prepared = port.open(i, position)
        s = prepared[0]
        if offset < length:
            if offset == 3:
                confirmed = st.confirm(m, i)
            s.update(mode=ref["mode"], targets=targets, refill=confirmed and offset == 3,
                     exposure=.5 if ref["mode"] == "dip" and not confirmed else 1.)
        s.update(confirmed=confirmed if offset < length else False, left=max(0, length-offset-1),
                 trigger=signals[i-m.start]["mode"])
        if offset >= length:
            s["refill"] = False
        position = st.execute(port, i, s, prepared[1], plan)
        tape.append(position)
        rec = st.mark(m, i, port.index, position, start, "hold" if offset < length else "exit")
        grid = st.intraday(position, marks, i, rec)
        checked_grid(position, m.bars[i], port.index, grid)
        grids.append(grid)
        if offset >= length and not position["positions"] and not position["due"] and not position["locks"]:
            break
    orders = [o for r in tape for o in r["orders"].values()]
    days = [r["day"] for r in tape]
    settled = len(tape) > length and not (position["positions"] or position["due"] or position["locks"])
    net = position["cash"]-capital if settled else None
    row = dict(start=start, mode=ref["mode"], cash=capital, scenario=plan.name, end=days[-1], settled=int(settled),
               first=len(tape[0]["positions"]), orders=len(orders), fills=sum(len(o["deals"]) for o in orders),
               lost=sum(o["lost"] for o in orders), no_fill=sum(not o["filled"] for o in orders),
               partial=sum(0 < o["filled"] < o["qty"] for o in orders), fees=fsum(o["fees"] for o in orders),
               net=net, pct=100*net/capital if settled else None, **st.risk(capital, days, grids))
    counts = audit(tape, row, ref, m, port.days, port.iso, port.index)
    assert not counts["actions"] and all(not r["actions"] for r in tape)
    row.update(minutes=len(grids)*241, refill=int(any(r["refill"] for r in tape)), verified_fills=counts["fills"])
    return row, tape


def ticket_rows(row, tape):
    for state in tape:
        for order in state["orders"].values():
            for minute, fill in order["deals"].items():
                yield dict(start=row["start"], cash=row["cash"], scenario=row["scenario"], day=state["day"],
                           code=order["code"], side=order["side"], submitted=order["start"], label=minute,
                           qty=fill[0], price=fill[1], fee=round(fill[2], 8))


def ledger_row(start, capital, state):
    orders = list(state["orders"].values())
    return dict(start=start, day=state["day"], capital=capital, phase=state["phase"], mode=state["mode"],
                left=state["left"], potential=state["clock"]["potential"], qualified=int(state["clock"]["qualified"]),
                first=state["clock"]["first"] or "", cash=round(state["cash"], 8), positions=len(state["positions"]),
                orders=len(orders), fills=sum(len(o["deals"]) for o in orders), due=sum(state["due"].values()),
                fees=round(fsum(o["fees"] for o in orders), 8), settled=int(state["settled"]))


def paper(port, work, root, capital, expected, reference, signals):
    m = port.m
    start = expected["start"]
    home = work/(start+"_"+str(capital))
    home.mkdir()
    desk = Round((m, m.bars[:, :, 0]), home, root, capital*100)
    for k, label in ((1, "high"), (2, "low")):
        desk.daily_frames["510300"][label] = m.ohlc[:, 0, k]
    rows = []
    seen = ""
    for i in range(port.days.index(start), len(port.days)):
        state = desk.session(i)
        assert not state["halt"] and state["day"] == port.days[i] and state["run"] == "PAPER"
        clock = state["clock"]
        assert not clock["revision"] and clock["origin"]["initial"] == list(map(int, expected["seed"].split()))
        assert clock["potential"] == signals[i-m.start]["mode"]
        if clock["qualified"]:
            assert not seen and state["day"] == expected["first"]
            seen = state["day"]
            assert state["targets"] == expected["names"].split() and state["mode"] == expected["mode"]
        if not seen:
            assert not state["positions"] and not state["orders"] and state["cash"] == capital
        else:
            base = reference[seen, capital][i-port.days.index(seen)]
            match(base, state)
            for key, item in state["orders"].items():
                assert all(abs(base["orders"][key][f]-item[f]) < 1e-6 for f in ("fees", "gross"))
        rows.append(ledger_row(start, capital, state))
        if state["settled"]:
            break
    assert seen == expected["first"] and len(desk.lookups) == 1
    result = json.loads(command(home, root/"Review312.pyz"))
    assert result["orders"] == sum(r["orders"] for r in rows)
    assert result["fills"] == sum(r["fills"] for r in rows)
    assert abs(result["fees"]-fsum(r["fees"] for r in rows)) < 1e-5
    assert result["settled"] == state["settled"] and result["end"] == state["day"]
    restart = False
    if seen:
        assert result["entered"]["day"] == seen
    if state["settled"] and i+1 < len(port.days):
        original = fingerprint(desk.ledger.parent)
        desk.attach()
        desk.prepare(i+1)
        for minute in (6, 33, 41, 111):
            desk.pulse(minute)
        assert desk.reads == 0 and desk.q._RUNTIME["done"] == port.days[i+1]
        assert original == fingerprint(desk.ledger.parent)
        restart = True
    summary = dict(start=start, capital=capital, status=expected["status"], first=seen, end=result["end"],
                   days=len(rows), orders=result["orders"], fills=result["fills"], fees=round(result["fees"], 8),
                   settled=int(state["settled"]), net=round(result["net"], 8) if state["settled"] else None,
                   reloads=desk.reloads, inactive=int(restart))
    return summary, rows


def calculate(m, computed):
    signals = computed[0]
    starts = computed[1]
    port = Portfolio(m)
    marks = {c: dict(price=m.bars[:, :, j, 3], traded=m.bars[:, :, j, 4] > 0) for j, c in enumerate(m.codes)}
    entries = sorted({r["first"] for r in starts if r["first"]})
    summary = []
    tickets = []
    paths = {}
    for first in entries:
        for capital in CAPITALS:
            for plan in st.PLAN:
                result = scenario(port, marks, signals, first, capital, plan)
                row = result[0]
                summary.append({k: round(v, 8) if isinstance(v, float) else v for k, v in row.items()})
                tickets.extend(ticket_rows(row, result[1]))
                if plan.name == "base":
                    paths[first, capital] = result[1]
    save("stress", summary, OUT)
    save("trades", tickets, OUT)
    print("verified stress", len(summary), "trades", len(tickets), flush=True)
    daily = []
    native = []
    with TemporaryDirectory() as folder:
        work = Path(folder)
        for capital in CAPITALS:
            root = unpack(work, capital*100)
            for idx, start in enumerate(starts):
                response = paper(port, work, root, capital, start, paths, signals)
                native.append(response[0])
                daily.extend(response[1])
                if idx % 10 == 0:
                    print("paper", capital, idx+1, len(daily), flush=True)
    save("paper", native, OUT)
    save("journal", daily, OUT)
    print("verified", len(native), "PAPER", len(daily), "days", flush=True)


if __name__ == "__main__":
    data = load()[0]
    calculate(data, compute(data))
