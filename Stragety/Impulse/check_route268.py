# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_route268.py. No connectivity, synthetic top of book. See V268.md."""
from datetime import datetime, timedelta
import json
from unittest.mock import patch

import pandas as pd

import check_qmt253 as core
from capital_core import BASE
from execution_review_core import folder, get, verify
from main_data import ROOT
from selection_core import assemble_pool, market_cache


OUT = ROOT / "v268"


class Desk(core.Counter):
    """Record simulated input and inspect the serialized request BEFORE mock submission."""
    def __init__(self, model, market):
        self.native = model.snapshot
        super().__init__(model, market)
        model.observed_at = self.now
        self.rows = []
        self.batches = set()
        self.ticks = set()
        self.panel = None

    def now(self):
        return datetime.fromisoformat(self.day) + timedelta(minutes=570 + self.t - 1, seconds=2)

    def snapshot(self, context, names, day, t, observed_ticks=None):
        if t == 30:
            return super().snapshot(context, names, day, t)
        assert observed_ticks == {} and context is self and t == self.t-2
        result = self.native(self, names, day, t, observed_ticks)
        assert all(result[c]["volume"] == self.m.bars[self.i, t, self.indices[c], 4] for c in names)
        for c in names:
            if result[c]["outside"]:
                self.outside.add((t, c))
        return result

    def get_market_data_ex(self, fields, names, period, start_time, end_time, count, dividend_type,
                           fill_data, subscribe):
        assert not fields and period == "1m" and start_time == end_time
        assert count == -1 and dividend_type == "none" and subscribe and not fill_data
        assert start_time == self.model.stamp(self.day.replace("-", ""), self.t-2)
        assert (self.i, self.t) not in self.batches
        self.batches.add((self.i, self.t))
        self.panel = list(names)
        columns = ("open", "high", "low", "close", "volume", "amount")
        return {name: pd.DataFrame([self.m.bars[self.i, self.t-2, self.indices[name[:6]]].tolist()],
                                   index=[start_time], columns=columns) for name in names}

    def get_full_tick(self, names):
        assert names == self.panel and (self.i, self.t) in self.batches-self.ticks
        self.ticks.add((self.i, self.t))
        result = {}
        for symbol in names:
            j = self.indices[symbol[:6]]
            price = float(self.m.bars[self.i, self.t-1, j, 3])
            volume = float(self.m.bars[self.i, :self.t, j, 4].sum())
            result[symbol] = dict(timetag=self.now().strftime("%Y%m%d %H:%M:%S"),
                                  lastPrice=price, volume=volume / 100, lastClose=float(self.m.reference[self.i, j]),
                                  askPrice=[round(price+.01, 2)], bidPrice=[round(price-.01, 2)],
                                  askVol=[1], bidVol=[1])
        return result

    def submit(self, op, kind, account, symbol, price_type, price, qty, name, quick, key, context):
        book = json.loads(self.saved)
        order = book["orders"][key]
        code = symbol[:6]
        side = 1 if op == 23 else -1
        ev = book["evidence"][str(self.t)]
        assert (order["start"], order["side"], order["code"], order["qty"], order["limit"]) == (
            self.t, side, code, qty, price)
        assert order["key"] == key and order["filled"] == 0
        assert ev["quote_start"] == ev["quote_end"] == self.now().isoformat()
        assert ev["quote_label"] == self.model.stamp(book["day"], self.t-2)
        j = self.indices[code]
        assert ev["quotes"][code]["close"] == self.m.bars[self.i, self.t-2, j, 3]
        r = order["price_check"]
        assert r["status"] == "ok" and r["source"] == ("ask" if side > 0 else "bid"), (key, r)
        assert r["limit"] == round(price * 100) and r["lag"] == 0
        assert r["minute_volume"] == ev["quotes"][code]["volume"]
        self.rows.append(dict(day=self.day, time=self.now().strftime("%H:%M"), code=code,
                              side="buy" if side > 0 else "sell", submit=qty, limit=r["limit"],
                              base=r["base"], margin=r["margin"], key=key, size=len(json.dumps(r).encode())))
        super().submit(op, kind, account, symbol, price_type, price, qty, name, quick, key, context)


def run():
    if not __debug__:
        raise RuntimeError("requires assertions")
    q = core.strategy()
    OUT.mkdir(exist_ok=True, parents=True)
    assert q.STOCKS == pd.read_csv(BASE/"members.csv", dtype=str).original.dropna().tolist()
    checked = market_cache(q.STOCKS, OUT)
    assert len(checked[0]) == 106 and len(checked[1]) == 1437
    print("verified 106 symbols", checked[1][0], checked[1][-1], flush=True)
    m = assemble_pool("original", q.STOCKS, checked[0], checked[1])
    row = get(ROOT/"v244", "risk").query("pool == 'original' and rule == 'strict' and age == 2 and rest == 10").iloc[0]
    data = verify(m, row)
    log = get(folder("original", "strict", 2, 10), "minutes")
    desk = Desk(q, m)
    with patch.object(core, "Counter", return_value=desk):
        replay = core.replay(q, m, log, data[0], data[2], data[1])
    assert len(replay) == 1105 and desk.batches == desk.ticks
    actual = pd.DataFrame(desk.rows)
    assert actual.key.is_unique and len(actual) == 554
    keys = ["day", "time", "code", "side", "submit", "limit"]
    prior = get(ROOT/"v266", "prices")
    frame = actual.merge(prior[keys+["one_tick", "one_tick_margin"]], on=keys, how="outer", validate="one_to_one")
    assert len(frame) == len(actual) and frame.base.eq(frame.one_tick).all()
    assert frame.margin.eq(frame.one_tick_margin).all()
    days = log.set_index("day")
    before = days.picks.shift(1, fill_value="")
    def within(r):
        if r.side == "buy":
            return r.time == "10:10" and r.code in days.loc[r.day, "picks"].split()
        exits = set(before[r.day].split()) - set(days.loc[r.day, "picks"].split())
        return r.time == "10:09" and r.code in exits
    frame["prior_scope"] = [int(within(r)) for r in frame.itertuples()]
    assert frame.prior_scope.sum() == 481
    frame["year"] = frame.day.str[:4]
    result = frame.groupby(["year", "side"], as_index=False).agg(
        orders=("key", "size"), old_scope=("prior_scope", "sum"), recorded=("margin", "count"),
        min_margin=("margin", "min"), max_book_bytes=("size", "max"))
    result["extra"] = result.recorded - result.old_scope
    result.to_csv(OUT/"records.csv", index=False)
    frame.to_csv(OUT/"details.csv", index=False)
    print(result.to_string(index=False))
    print("batches", len(desk.batches), "submitting", len(actual.drop_duplicates(["day", "time"])),
          "orders", len(actual), "extra", result.extra.sum(), "fills", replay.fills.sum(),
          "cancels", replay.cancels.sum(), "cash", replay.cash.iloc[-1])


if __name__ == "__main__":
    run()
