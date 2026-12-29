# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_rotation269.py. Offline. See V269.md."""
from copy import deepcopy
import json
from unittest.mock import Mock, patch

import pandas as pd

import check_qmt253 as core
from check_route268 import Desk
from capital_core import BASE
from execution_review_core import folder, get, verify
from main_data import ROOT
from selection_core import assemble_pool, market_cache


OUT = ROOT / "v269"


class Reading:
    """No account methods. Replay a completed bar and a synthetic book in the next minute."""
    get_market_data_ex = Desk.get_market_data_ex
    get_full_tick = Desk.get_full_tick
    now = Desk.now

    def __init__(self, q, m):
        self.m = m
        self.model = q
        self.batches = set()
        self.ticks = set()
        self.indices = {c: j for j, c in enumerate(m.codes)}
        q.observed_at = self.now
        q.save = self.save
        q._log = Mock()

    def save(self, state):
        self.saved = json.loads(json.dumps(state, allow_nan=False))


def observations(m, log):
    q = core.strategy()
    assert q.MODE == "OBSERVE" and not q.ACCOUNT
    reader = Reading(q, m)
    table = {}
    pages = []
    prior = []
    for row in log.itertuples():
        targets = row.picks.split()
        exits = [code for code in prior if code not in targets]
        prior = targets[:]
        check = dict(targets=targets, exit_watch=exits)
        if not q.needs_rotation(check):
            continue
        reader.day = row.day
        reader.i = m.days.get_loc(row.day)
        day = row.day.replace("-", "")
        refs = {c: float(m.reference[reader.i, reader.indices[c]]) for c in targets}
        state = dict(check, day=day, mode=row.mode, left=row.left, refs=refs, opening={}, orders={},
                     positions={}, budget=None, exhausted=[], last=39, preview=None, halt="", refill=False,
                     capital=q.OBSERVE_CAPITAL, exposure=row.exposure)
        for minute in (41, 60):
            reader.t = minute
            if minute == 41:
                q.read_minute(reader, state, minute)
                assert state["reads"]["1010"]["status"] == "ok"
            else:
                before = deepcopy(state)
                q.observe_rotation(reader, state)
                assert all(reader.saved[k] == before[k] for k in before)
        result = reader.saved["rotation_read"]
        assert result["status"] == "ok" and result["label"] == day+"102800"
        assert result["start"].endswith("T10:29:02") and result["codes"] == targets
        assert all(x["status"] == "ok" for x in result["book"].values())
        assert not reader.saved["orders"]
        if not table:
            start = q.result_page(dict(state, mode="cash", targets=[], long_move=0., short_move=0.,
                                       snapshot={q.ETF: dict(close=1.)}, eligible=0), history_only=True)
            pages.append(start.split("<body>")[0].replace("十点核查", "历史换仓演示") +
                         "<body><h1>历史换仓演示 · 构造盘口</h1><p>盘口按上一分钟收盘上下各一分构造，"
                         "时间为模拟。没有真实账户或真实成交。</p>")
        pages.append("<hr><h2>" + row.day + "　退出目标 " + " ".join(exits) + "</h2>")
        pages.append(q.rotation_panel(state))
        table[day] = reader.saved
    assert len(reader.ticks) == len(reader.batches) == len(table)*2
    (OUT/"example_rotation.html").write_text("\n".join(pages)+"</body></html>", encoding="utf8")
    return table


def compare(q, m, table, log, data):
    desk = Desk(q, m)
    original = q.propose
    once = {}

    def inspect(state, minute, quotes, cash, free):
        day = state["day"]
        if minute == 60 and day in table:
            assert day not in once and not q.outstanding(state)
            assert q.start_buy(state) == minute
            actual = table[day]["rotation_read"]
            initial = table[day]["reads"]["1010"]
            assert state["targets"] == actual["codes"]
            assert all(quotes[c] == actual["quotes"][c] for c in state["targets"])
            first = initial["quotes"]
            names = state["targets"]
            for c in names:
                assert first[c]["ref"] == quotes[c]["ref"] and min(first[c]["volume"], quotes[c]["volume"]) > 0
                assert not first[c]["outside"] and not quotes[c]["outside"]
            inputs = dict(early=first,
                          price={c: dict(first[c], close=quotes[c]["close"]) for c in names},
                          volume={c: dict(first[c], volume=quotes[c]["volume"]) for c in names})
            once[day] = {}
            for label, values in inputs.items():
                trial = deepcopy(state)
                requests = original(trial, minute, values, cash, free)
                once[day][label] = {o["code"]: o["qty"] for o in requests}
            once[day]["held"] = set(state["positions"])
        return original(state, minute, quotes, cash, free)

    with patch.object(core, "Counter", return_value=desk), patch.object(q, "propose", side_effect=inspect):
        core.replay(q, m, log, data[0], data[2], data[1])
    return once


def run():
    if not __debug__:
        raise RuntimeError("requires assertions")
    OUT.mkdir(exist_ok=True, parents=True)
    q = core.strategy()
    assert q.STOCKS == pd.read_csv(BASE/"members.csv", dtype=str).original.dropna().tolist()
    checked = market_cache(q.STOCKS, OUT)
    assert len(checked[0]) == 106 and len(checked[1]) == 1437
    print("verified 106 symbols", checked[1][0], checked[1][-1], flush=True)
    m = assemble_pool("original", q.STOCKS, checked[0], checked[1])
    row = get(ROOT/"v244", "risk").query("pool == 'original' and rule == 'strict' and age == 2 and rest == 10").iloc[0]
    log = get(folder("original", "strict", 2, 10), "minutes")
    assert len(log) == 1105
    table = observations(m, log)
    data = verify(m, row)
    earlier = compare(q, m, table, log, data)
    orders = data[2]
    buy = orders.loc[orders.side.eq(1) & orders.minute.eq(60)]
    expected = {(o.date.replace("-", ""), o.code): o for o in buy.itertuples()}
    assert len(expected) == len(buy) == 20
    out = []
    for day, state in table.items():
        for code in state["targets"]:
            r = state["rotation_read"]["terms"][code]
            assert not r["changed_ref"]
            start = r["before"]
            order = expected.pop((day, code), None)
            if order:
                assert round(order.limit * 100) == r["limit"] == state["rotation_read"]["book"][code]["limit"]
            out.append(dict(day=day, code=code, exits=" ".join(state["exit_watch"]),
                            limit_early=start["limit"], limit_at=r["limit"],
                            lots_early=start["lots"], lots_at=r["lots"],
                            held=int(code in earlier[day]["held"]) if day in earlier else None,
                            qty_early=earlier[day]["early"].get(code, 0) if day in earlier else None,
                            qty_price=earlier[day]["price"].get(code, 0) if day in earlier else None,
                            qty_volume=earlier[day]["volume"].get(code, 0) if day in earlier else None,
                            qty_at=order.submit if order else 0, matched=int(bool(order))))
    frame = pd.DataFrame(out)
    frame.to_csv(OUT/"rotation.csv", index=False)
    print("watched days", len(table), "once", len(earlier), "watched", len(frame), "missed", sorted(expected))
    print(frame.loc[frame.qty_early.ne(frame.qty_at) | frame.qty_price.ne(frame.qty_early)
                    | frame.qty_volume.ne(frame.qty_early)].to_string(index=False))
    for key in ["limit", "lots", "qty"]:
        change = frame[key+"_early"].notna() & frame[key+"_early"].ne(frame[key+"_at"])
        print(key, change.sum(), "matched", frame.loc[change, "matched"].sum())
    assert not expected and frame.matched.sum() == 20


if __name__ == "__main__":
    run()
