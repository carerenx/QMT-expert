# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_qmt253.py. Offline only. See V253.md."""
from collections import defaultdict
import importlib.util
import json
import math
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from capital_core import BASE
from execution_review_core import folder, get, verify
from listing_core import LISTINGS, release
from main_data import ROOT
from rematch_core import Router
from selection_core import assemble_pool, market_cache

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "MyPy-Q" / "QMT_宽基脉冲_v253_原105.py"
OUT = ROOT / "v253"


def strategy():
    spec = importlib.util.spec_from_file_location("impulse253", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Counter:
    """Fake QMT API only. No connection, clock, broker, file or quote dependencies in the model."""

    do_back_test = False

    def __init__(self, model, market):
        self.m = market
        self.indices = {c: j for j, c in enumerate(market.codes)}
        self.dates = market.days.strftime("%Y-%m-%d").tolist()
        self.pos = {}
        self.cash = 50000.
        self.due = defaultdict(float)
        self.model = model
        model.get_trade_detail_data = self.query
        model.passorder = self.submit
        model.cancel = self.cancel
        model.snapshot = self.snapshot
        model.save = self.save
        model._log = lambda message: None
        model.history_at = lambda context, day: (self.prior_dates, self.prior)
        model.CONFIRMED_SHARES = {}
        model.ACCOUNT = "mock"
        model.LIVE_CAPITAL = self.cash
        model.MODE = "LIVE"

    def is_last_bar(self):
        return True

    def reset(self, i):
        self.i = i
        self.day = self.dates[i]
        self.cash += self.due.pop(i, 0.)
        self.free = self.pos.copy()
        self.splits = 0
        self.outside = set()
        for code, qty in self.pos.items():
            j = self.indices[code]
            net = float(self.m.div[i, j])
            split = float(self.m.split[i, j])
            if net:
                self.due[i + 5] += qty * net
            if split != 1:
                listing = release(code, self.day, split, qty, self.dates)
                available = listing[0]
                added = listing[1]
                self.splits += 1
                self.model.CONFIRMED_SHARES[self.day.replace("-", ""), code] = (
                    qty, qty + added, LISTINGS[code, self.day][1].replace("-", ""))
                self.pos[code] += added
                if available == self.day:
                    self.free[code] += added
        self.router = Router(10, early=True)
        self.router.begin(self.m, i, True, self.indices)
        self.orders = {}
        self.deals = []
        self.cancels = set()
        self.events = defaultdict(list)
        self.saved = None

    def snapshot(self, context, names, day, t, observed_ticks=None):
        assert context is self and day == self.day.replace("-", "")
        assert t == 30 or t == self.t - 2
        quotes = {}
        for c in names:
            j = self.indices[c]
            bar = self.m.bars[self.i, t, j]
            row = dict(zip(("open", "high", "low", "close", "volume", "amount"), bar.tolist()))
            quotes[c] = self.model.quote_from(row, self.m.reference[self.i, j])
            assert quotes[c]["volume"] == bar[4]
            if quotes[c]["outside"]:
                self.outside.add((t, c))
        return quotes

    def save(self, data):
        self.saved = json.dumps(data, allow_nan=False)

    def query(self, account, kind, what):
        assert account == "mock" and kind == "STOCK"
        if what == "ORDER":
            return list(self.orders.values())
        if what == "DEAL":
            return self.deals[:]
        if what == "ACCOUNT":
            return [SimpleNamespace(m_dAvailable=self.cash)]
        assert what == "POSITION"
        return [SimpleNamespace(m_strInstrumentID=c, m_nVolume=n, m_nCanUseVolume=self.free.get(c, 0))
                for c, n in self.pos.items()]

    def submit(self, op, kind, account, symbol, price_type, price, qty, name, quick, key, context):
        assert context is self and (kind, account, price_type, name, quick) == (1101, "mock", 11, "Impulse253", 1)
        assert op in (23, 24) and key not in self.orders
        assert key in json.loads(self.saved)["orders"]
        side = 1 if op == 23 else -1
        code = symbol[:6]
        assert symbol == self.model.symbol(code) and code in self.model.STOCKS
        if side == -1:
            assert 0 < qty <= self.free[code]
        assert (self.t - 2, code) not in self.outside
        self.orders[key] = SimpleNamespace(m_strRemark=key, m_strInstrumentID=code, m_nVolumeTotalOriginal=qty,
                                           m_dLimitPrice=price, m_strOrderSysID="S"+key, m_nOrderStatus=50,
                                           m_nVolumeTraded=0, side=side)
        self.router.place(self.t, (key, code, side, qty, price), "strict", self.events)

    def cancel(self, system, account, kind, context):
        assert context is self and (account, kind) == ("mock", "STOCK")
        key = system[1:]
        assert system == self.orders[key].m_strOrderSysID and key not in self.cancels
        assert json.loads(self.saved)["orders"][key]["cancel"]
        self.cancels.add(key)
        return True

    def notify(self, t):
        self.t = t
        for event in self.events.pop(t, []):
            key = event[0]
            kind = event[1]
            o = self.orders[key]
            c = o.m_strInstrumentID
            if kind == "cancel_requested":
                continue
            if kind in ("canceled", "filled"):
                o.m_nOrderStatus = 56 if kind == "filled" else (53 if event[2] else 54)
                o.m_nVolumeTraded = event[2]
                continue
            assert kind == "trade"
            n = event[2]
            px = event[4]
            fee = event[5]
            self.deals.append(SimpleNamespace(m_strRemark=key, m_strInstrumentID=c, m_nVolume=n,
                                              m_strOrderSysID=o.m_strOrderSysID, m_strTradeID=event[3],
                                              m_dPrice=px, m_dComssion=fee))
            self.pos[c] = self.pos.get(c, 0) + n * o.side
            if o.side < 0:
                self.free[c] -= n
            if not self.pos[c]:
                del self.pos[c]
            self.cash -= n * px * o.side + fee
        self.router.advance(t, self.events)


def replay(q, m, log, daily, orders, trades):
    counter = Counter(q, m)
    history = {c: list(zip(m.close[:, j].tolist(), m.reference[:, j].tolist(), m.amount.iloc[:, j].tolist()))
               for j, c in enumerate(m.codes)}
    dates = m.days.strftime("%Y%m%d").tolist()
    start = m.days.get_loc(log.iloc[0].day)
    state = None
    results = []
    seen = []
    fills = []
    for i, record in enumerate(log.itertuples(), start):
        counter.reset(i)
        day = dates[i]
        assert record.day == counter.day
        old = state
        counter.prior_dates = dates[i-20:i]
        counter.prior = {c: history[c][i-20:i] for c in q.CODES}
        state = q.open_day(counter, old, day)
        assert state["idle"] == 0.
        for name in ("prior", "snapshot", "dates"):
            del state[name]
        expected = (record.mode, record.left, record.picks, record.exposure, record.refill)
        actual = (state["mode"], state["left"], " ".join(state["targets"]), state["exposure"], int(state["refill"]))
        assert actual == expected, (day, actual, expected)
        initial = counter.cash
        if set(state["targets"]) != set(counter.pos) or state["refill"]:
            for t in range(40, 112):
                counter.notify(t)
                q.live_step(counter, state, t)
                state = json.loads(counter.saved)
                assert not state["halt"] and state["positions"] == counter.pos, (day, t)
                if not q.outstanding(state) and t >= (99 if not state["targets"] else q.start_buy(state)+19):
                    break
        assert not counter.events and not q.outstanding(state)
        closed = counter.router.close(initial)
        submitted = closed[0]
        balance = closed[1]
        assert math.isclose(balance, counter.cash, rel_tol=0, abs_tol=1e-6)
        seen.extend(submitted)
        fills.extend(counter.router.trades)
        assert len(submitted) == record.orders and len(counter.deals) == record.fills, (day, len(submitted), record)
        assert abs(counter.cash - daily.loc[record.day, "cash"]) < 1e-6, (day, counter.cash)
        results.append(dict(day=record.day, mode=state["mode"], signal=int(bool(state["targets"]) and (not old or not old["left"])),
                            refill=int(state["refill"]), orders=len(submitted), fills=len(counter.deals),
                            cancels=len(counter.cancels), splits=counter.splits, cash=round(counter.cash, 6),
                            outside=sum(t == 30 for t, c in counter.outside),
                            other=sum(t != 30 for t, c in counter.outside)))
    for rows, expected in [(seen, orders), (fills, trades)]:
        actual = pd.DataFrame(rows, columns=expected.columns)
        actual["date"] = actual.date.dt.strftime("%Y-%m-%d")
        pd.testing.assert_frame_equal(actual, expected, check_dtype=False, rtol=0., atol=1e-7)
    assert not counter.pos and not counter.due
    return pd.DataFrame(results)


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    q = strategy()
    OUT.mkdir(parents=True, exist_ok=True)
    codes = pd.read_csv(BASE / "members.csv", dtype=str).original.dropna().tolist()
    assert q.STOCKS == codes == sorted(pd.read_csv(HERE / "original105.csv", dtype=str).code)
    cached = market_cache(codes, OUT)
    cache = cached[0]
    dates = cached[1]
    assert len(cache) == 106 and len(dates) == 1437
    print("106 symbols checked", dates[0], dates[-1], flush=True)
    m = assemble_pool("original", codes, cache, dates)
    row = get(ROOT/"v244", "risk").query("pool == 'original' and rule == 'strict' and age == 2 and rest == 10").iloc[0]
    verified = verify(m, row)
    daily = verified[0]
    trades = verified[1]
    orders = verified[2]
    log = get(folder("original", "strict", 2, 10), "minutes")
    assert len(log) == 1105 and len(orders) == 554 and len(trades) == 560
    result = replay(q, m, log, daily, orders, trades)
    result.to_csv(OUT/"sessions.csv", index=False)
    summary = result.groupby(result.day.str[:4].rename("year")).agg(
        days=("day", "size"), signals=("signal", "sum"), refills=("refill", "sum"),
        orders=("orders", "sum"), fills=("fills", "sum"), cancels=("cancels", "sum"),
        splits=("splits", "sum"), cash=("cash", "last"), outside=("outside", "sum"),
        flagged_days=("outside", lambda counts: (counts > 0).sum()), other=("other", "sum"))
    assert summary.signals.sum() == 47
    summary.to_csv(OUT/"replay.csv")
    print(summary.to_string())


if __name__ == "__main__":
    run()
