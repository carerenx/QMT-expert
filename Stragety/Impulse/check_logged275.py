# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_logged275.py. Simulated desk and offline public fixtures. See V275.md."""
from copy import deepcopy
from datetime import datetime
import json
from unittest.mock import patch

import pandas as pd

import check_qmt253 as core
from capital_core import BASE
from check_depth273 import quote
from check_pairs272 import PAIRS, batch
from check_route268 import Desk
from check_size274 import condition, names_for
from execution_review_core import folder, get, verify
from main_data import ROOT
from selection_core import assemble_pool, market_cache


OUT = ROOT/"v275"


def verify_record(order, tick):
    price = order["price_check"]
    record = order["depth_check"]
    side = order["side"]
    qty = order["qty"]
    limit = round(order["limit"]*100)
    name = "ask" if side > 0 else "bid"
    levels = [[round(p*100), v] for p, v in zip(tick[name+"Price"], tick[name+"Vol"])]
    assert price["status"] == "ok" and price["timetag"] == tick["timetag"]
    assert record["depth"] == dict(side=side, levels=levels)
    assert record["qty"] == qty and record["limit"] == limit
    margin = side*(price["edge"]-limit)
    assert record["margin"] == margin == price["margin"]
    eligible = [v for p, v in levels if p and (p-limit)*side <= 0]
    assert record["total"] == sum(eligible) and record["top"] == levels[0][1]
    state = "ok"
    if margin < 0:
        state = "outside"
    elif not levels[0][0]:
        state = "empty"
    elif not eligible:
        state = "unreachable"
    assert record["status"] == state
    for unit, factor in [("lots", 100), ("shares", 1)]:
        level = next((i for i in range(1, len(eligible)+1)
                      if state == "ok" and sum(eligible[:i])*factor >= qty), 0)
        assert record[unit] == level
        if state == "ok":
            label = "首档够量" if level == 1 else (f"需第{level}档" if level else "五档不足")
            assert record["if_"+unit] == label
    return record


class FiveLevels(Desk):
    def get_full_tick(self, names):
        result = super().get_full_tick(names)
        for item in result.values():
            last = round(item["lastPrice"]*100)
            item.update(askPrice=[(last+k)/100 for k in range(1, 6)], askVol=[1, 2, 3, 4, 5],
                        bidPrice=[(last-k)/100 for k in range(1, 6)], bidVol=[60, 40, 100, 200, 500])
        self.latest = deepcopy(result)
        return result

    def submit(self, op, kind, account, symbol, price_type, price, qty, name, quick, key, context):
        saved = json.loads(self.saved)
        order = saved["orders"][key]
        tick = self.latest[symbol]
        depth = verify_record(order, tick)
        start = self.model.start_buy(saved) if op == 23 else 40
        prior = [other for k, other in saved["orders"].items() if k != key and other["code"] == order["code"]
                 and other["side"] == order["side"]]
        note_size = len(json.dumps(depth, ensure_ascii=False).encode("utf8"))
        super().submit(op, kind, account, symbol, price_type, price, qty, name, quick, key, context)
        last = max(prior, key=lambda v: v["start"]) if prior else None
        if last:
            assert last["final"] == last["filled"] and last["start"] < self.t
            assert last["qty"] == last["depth_check"]["qty"]
        previous = last["qty"] if last else 0
        filled = last["filled"] if last else 0
        self.rows[-1].update(initial=int(self.t == start), repeated=int(bool(prior)), previous=previous,
                             filled_before=filled, resized=int(bool(last) and previous != qty),
                             odd=int(qty%100 != 0), note_bytes=note_size, lots=depth["lots"], shares=depth["shares"])


def simulated():
    q = core.strategy()
    assert q.MODE == "OBSERVE" and not q.ACCOUNT and not q.LIVE_CAPITAL
    assert q.STOCKS == pd.read_csv(BASE/"members.csv", dtype=str).original.dropna().tolist()
    checked = market_cache(q.STOCKS, OUT)
    assert len(checked[0]) == 106 and len(checked[1]) == 1437
    print("verified 106 symbols", checked[1][0], checked[1][-1], flush=True)
    m = assemble_pool("original", q.STOCKS, checked[0], checked[1])
    selection = get(ROOT/"v244", "risk").query("pool == 'original' and rule == 'strict' and age == 2 and rest == 10")
    assert len(selection) == 1
    data = verify(m, selection.iloc[0])
    log = get(folder("original", "strict", 2, 10), "minutes")
    desk = FiveLevels(q, m)
    with patch.object(core, "Counter", return_value=desk):
        replay = core.replay(q, m, log, data[0], data[2], data[1])
    assert len(replay) == 1105 and desk.batches == desk.ticks and len(desk.ticks) == 1588
    assert replay.fills.sum() == 560 and replay.cancels.sum() == 44
    frame = pd.DataFrame(desk.rows)
    assert len(frame) == 554 and frame.key.is_unique
    prior = get(ROOT/"v268", "details")
    cols = ["key", "day", "time", "code", "side", "limit", "submit", "base", "margin", "size"]
    pd.testing.assert_frame_equal(frame[cols], prior[cols])
    frame["year"] = frame.day.str[:4]
    summary = frame.groupby(["year", "side"], as_index=False).agg(
        verified=("key", "size"), initial=("initial", "sum"), repeated=("repeated", "sum"),
        resized=("resized", "sum"), odd=("odd", "sum"), max_bytes=("note_bytes", "max"))
    repeats = frame.loc[frame.repeated.eq(1)].copy()
    repeats["outcome"] = "partial"
    repeats.loc[repeats.filled_before.eq(0), "outcome"] = "empty"
    repeats.loc[repeats.previous.eq(repeats.filled_before), "outcome"] = "full"
    repeats["increase"] = repeats.submit.gt(repeats.previous)
    repeats["decrease"] = repeats.submit.lt(repeats.previous)
    repeats["same"] = repeats.submit.eq(repeats.previous)
    repeats["match_remaining"] = repeats.submit.eq(repeats.previous-repeats.filled_before)
    repeat_summary = repeats.groupby(["side", "outcome"], as_index=False).agg(
        orders=("key", "size"), days=("day", "nunique"), stocks=("code", "nunique"),
        increase=("increase", "sum"), decrease=("decrease", "sum"), same=("same", "sum"),
        match_remaining=("match_remaining", "sum"))
    assert repeat_summary.orders.sum() == 48 and repeat_summary.same.sum() == 7
    repeat_summary.to_csv(OUT/"repeat.csv", index=False)
    print(repeat_summary.to_string(index=False))
    summary.to_csv(OUT/"logged.csv", index=False)
    frame.to_csv(OUT/"orders.csv", index=False)
    print(summary.to_string(index=False))
    print("totals", summary[["verified", "initial", "repeated", "resized", "odd"]].sum().to_dict(),
          "max bytes", summary.max_bytes.max(), "cash", replay.cash.iloc[-1])
    print("synthetic tests exercised", sorted(set(frame.lots)), sorted(set(frame.shares)))


def archived():
    q = core.strategy()
    assert q.MODE == "OBSERVE" and not q.ACCOUNT and not q.LIVE_CAPITAL
    checked = 0
    for label, a, b in PAIRS:
        first = batch(q, a, label)
        second = batch(q, b, label)
        for mode, names in names_for(label, first, second).items():
            for rec in condition(q, label, first, second, mode, names):
                if rec["pair"] != "ok":
                    continue
                source = first if rec["read"] == 1 else second
                code = rec["code"]
                tick = source["ticks"][code]
                end = datetime.fromisoformat(source["rows"][code]["end"]).replace(tzinfo=None)
                minute = end.hour*60 + end.minute - 570 + 1
                order = dict(code=code, side=1, limit=rec["limit"]/100, qty=rec["qty"])
                q.note_prices([order], {q.symbol(code): tick}, {code: quote(first, code)},
                              end.strftime("%Y%m%d"), minute, end, end)
                result = verify_record(order, tick)
                for field in ("margin", "status", "top", "total"):
                    assert result[field] == rec[field]
                for field in ("lots", "shares"):
                    assert result[field] == rec[field+"_trial"]
                checked += 1
    assert checked == 40
    print("archived conditional checks", checked)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(parents=True, exist_ok=True)
    archived()
    simulated()
