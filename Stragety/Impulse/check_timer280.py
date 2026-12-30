# -*- coding: utf-8 -*-
# 离线模拟 python Stragety/Impulse/check_timer280.py。历史原105股与510300，见V280.md。
# 原脚本定时器、历史和分钟表、临时文件账本、申报后同分钟重载。仅内存模拟柜台，禁止接入交易端。
from datetime import datetime, timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pandas as pd

from capital_core import BASE
from check_qmt253 import Counter, HERE, SOURCE, strategy
from execution_review_core import folder, get, verify
from main_data import ROOT
from observation_core import require
from selection_core import assemble_pool, market_cache

OUT = ROOT/"v280"
SCRIPT = "6ec9c49e163b639c0aba8435d6b7af5a0a17ae341d6c165494c18e04f1f60441"
FIELDS = ["open", "high", "low", "close", "volume", "amount"]


def load_model():
    require(sha256(SOURCE.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == SCRIPT, "model changed")
    q = strategy()
    require(q.MODE == "OBSERVE" and q.LIVE_CAPITAL == 0 and not q.ACCOUNT, "use unconfigured copy")
    return q


def filesystem(root):
    location = Path(root).resolve()
    require(location.is_dir(), "unknown work area")
    def home(key):
        require(key == "~", "only scratch home")
        return str(location)
    local = SimpleNamespace(join=os.path.join, dirname=os.path.dirname, exists=os.path.exists, expanduser=home)
    return SimpleNamespace(path=local, makedirs=os.makedirs, listdir=os.listdir, fsync=os.fsync, replace=os.replace)


def clock(day, minute, second):
    return datetime.strptime(day, "%Y%m%d")+timedelta(minutes=569+minute, seconds=second)


class TimerCounter(Counter):
    """Reuse matching and event notifications. All native reads and writes go through the timer."""
    load_script = staticmethod(load_model)

    def __init__(self, market, root):
        super().__init__(self.load_script(), market)
        self.fs = filesystem(root)
        self.calendar = market.days.strftime("%Y%m%d").tolist()
        self.activations = 0
        self.daily_frames = {
            c: pd.DataFrame(dict(close=market.close[:, j], preClose=market.reference[:, j],
                                 amount=market.amount.iloc[:, j].to_numpy()), index=self.calendar)
            for j, c in enumerate(market.codes)}
        self.attach()

    def attach(self):
        q = self.load_script()
        q.get_trade_detail_data = self.query
        q.passorder = self.submit
        q.cancel = self.cancel
        q._log = lambda message: None
        q.os = self.fs
        q.datetime = SimpleNamespace(datetime=SimpleNamespace(now=lambda: self.now))
        q.CONFIRMED_SHARES = self.model.CONFIRMED_SHARES.copy()
        q.ACCOUNT = "mock"
        q.LIVE_CAPITAL = 50000.
        q.MODE = "LIVE"
        self.model = q
        self.registered = None
        q.init(self)
        require(self.registered == "pulse_timer", "timer not registered")
        self.activations += 1

    def run_time(self, callback, interval, start, exchange):
        require(self.registered is None and interval == "3nSecond" and exchange == "SH"
                and start == "2020-01-02 09:00:00", "timer arguments")
        self.registered = callback

    def reset(self, i):
        super().reset(i)
        self.today = self.calendar[i]
        self.pulses = 0
        self.reads = 0
        self.warmed = False
        self.canceled_at = {}
        self.ledger = Path(self.model.path_for(self.today))
        require(not self.ledger.exists(), "unexpected prior ledger")

    def get_trading_dates(self, symbol, start, end, count, period):
        require((symbol, start, end, count, period) == ("510300.SH", "", self.today, 21, "1d"), "calendar")
        return self.calendar[self.i-20:self.i+1]

    def get_market_data_ex(self, fields, symbols, period, start_time, end_time, count, dividend_type,
                           fill_data, subscribe):
        require(fields == [] and count == -1 and dividend_type == "none" and not fill_data, "market options")
        q = self.model
        require(symbols and len(symbols) == len(set(symbols))
                and all(q.symbol(s[:6]) == s and s[:6] in self.indices for s in symbols), "invalid universe")
        if period == "1d":
            require(not subscribe and start_time == self.calendar[self.i-20]
                    and end_time == self.calendar[self.i-1] and self.t == 33, "future daily data")
            return {s: self.daily_frames[s[:6]].iloc[self.i-20:self.i] for s in symbols}
        require(period == "1m" and subscribe, "minute feed")
        if self.t == 6:
            require(start_time == self.today+"093000" and end_time == self.today+"093500", "warm-up")
            self.warmed = True
            first = 0
            last = 5
        else:
            last = 30 if self.t == 33 else self.t-2
            first = last
            require(start_time == end_time == q.stamp(self.today, last), "wrong minute requested")
        require(self.warmed and last < self.t, "lookahead")
        labels = [q.stamp(self.today, t) for t in range(first, last+1)]
        self.reads += 1
        return {s: pd.DataFrame(self.m.bars[self.i, first:last+1, self.indices[s[:6]]],
                                index=labels, columns=FIELDS) for s in symbols}

    def get_full_tick(self, symbols):
        return {s: dict(lastClose=float(self.m.reference[self.i, self.indices[s[:6]]])) for s in symbols}

    def read_state(self):
        state = json.loads(self.ledger.read_bytes())
        require(state["day"] == self.today and state["run"] == "LIVE" and not state["halt"],
                "halt or ledger mismatch "+self.today+" "+state.get("halt", ""))
        return state

    def submit(self, op, kind, account, symbol, price_type, price, qty, name, quick, key, context):
        self.saved = self.ledger.read_text(encoding="utf8")
        state = json.loads(self.saved)
        order = state["orders"][key]
        require(order["price_check"]["status"] == "unknown" and "depth_check" not in order, "invented book")
        quote = state["evidence"][str(self.t)]["quotes"][symbol[:6]]
        require(not quote["outside"] and quote["volume"] ==
                self.m.bars[self.i, self.t-2, self.indices[symbol[:6]], 4], "volume or amount")
        super().submit(op, kind, account, symbol, price_type, price, qty, name, quick, key, context)

    def cancel(self, system, account, kind, context):
        self.saved = self.ledger.read_text(encoding="utf8")
        result = super().cancel(system, account, kind, context)
        self.canceled_at[system[1:]] = self.t
        return result

    def pulse(self, t, second=3):
        self.t = t
        self.now = clock(self.today, t, second)
        getattr(self.model, self.registered)(self)
        self.pulses += 1
        require("error" not in self.model._RUNTIME,
                self.now.isoformat()+" "+str(self.model._RUNTIME.get("error")))

    def run_day(self, i):
        self.reset(i)
        before = self.activations
        initial = self.cash
        self.pulse(6)
        self.pulse(33)
        state = self.read_state()
        require(state["positions"] == self.pos and not state["orders"]
                and state["captured"] == self.now.isoformat(), "opening state or time")
        active = set(state["targets"]) != set(state["opening"]) or state["refill"]
        for t in range(40, 113):
            if not active and t not in (40, 41, 60, 100):
                continue
            self.notify(t)
            prior = set(self.orders)
            self.pulse(t)
            if prior != set(self.orders):
                self.restart(t)
            if t >= 100 and self.model._RUNTIME.get("done") == self.today:
                break
        state = self.read_state()
        require(state["positions"] == self.pos and set(state["orders"]) == set(self.orders), "closing mismatch")
        require(not self.model.outstanding(state) and not self.events and not self.router.live, "unresolved orders")
        for key, order in state["orders"].items():
            require(order["filled"] == order["final"] == self.orders[key].m_nVolumeTraded, "terminal mismatch")
        result = self.router.close(initial)
        require(abs(result[1]-self.cash) < 1e-6, "cash mismatch")
        orders = result[0]
        require(len(orders) == len(self.orders), "unexpected order count")
        for key, minute in self.canceled_at.items():
            require(state["orders"][key]["start"]+1 == minute, "late cancel")
        require(self.activations-before == len({o["start"] for o in state["orders"].values()}), "reload count")
        info = dict(day=self.day, mode=state["mode"], left=state["left"], picks=" ".join(state["targets"]),
                    exposure=state["exposure"], refill=int(state["refill"]), cash=self.cash,
                    orders=len(orders), fills=len(self.deals), cancels=len(self.cancels), splits=self.splits,
                    pulses=self.pulses, reloads=self.activations-before, reads=self.reads,
                    unknown=sum(o["price_check"]["status"] == "unknown" for o in state["orders"].values()))
        return info, orders, self.router.trades

    def restart(self, t):
        first = self.read_state()
        keys = set(self.orders)
        cancels = set(self.cancels)
        require(keys == set(first["orders"]) and first["last"] == t, "unrecorded requests before reload")
        self.attach()
        self.pulse(t, 6)
        second = self.read_state()
        require(set(self.orders) == keys == set(second["orders"]) and self.cancels == cancels
                and all(first[k] == second[k] for k in ("last", "positions", "budget", "targets", "halt")),
                "repeat after reload")

def summary_for(rows):
    return rows.groupby(rows.day.str[:4].rename("year")).agg(
        days=("day", "size"), pulses=("pulses", "sum"), reads=("reads", "sum"), reloads=("reloads", "sum"),
        orders=("orders", "sum"), fills=("fills", "sum"), cancels=("cancels", "sum"),
        unknown=("unknown", "sum"), splits=("splits", "sum"), cash=("cash", "last"))


def check_rows(rows, baseline, fields):
    data = pd.DataFrame(rows, columns=baseline.columns)
    data["date"] = data.date.dt.strftime("%Y-%m-%d")
    pd.testing.assert_frame_equal(data[fields], baseline[fields], check_dtype=False, rtol=0., atol=1e-7)
    return data


def replay(market, output, counter_type=TimerCounter):
    dates = market.days
    start = dates.get_loc("2022-01-04")
    stop = dates.get_loc("2026-07-28")+1
    sessions = []
    orders = []
    fills = []
    with TemporaryDirectory(prefix="timer280_", dir=output) as work:
        counter = counter_type(market, work)
        for i in range(start, stop):
            try:
                result = counter.run_day(i)
            except Exception as exc:
                msg = f"{counter.day} {getattr(counter, 't', 'unknown')} {type(exc).__name__} {exc}"
                (output/"failure.txt").write_text(msg, encoding="utf8")
                raise
            sessions.append(result[0])
            orders.extend(result[1])
            fills.extend(result[2])
            if len(sessions) % 50 == 0 or len(sessions) in (1, 25):
                print("sessions", len(sessions), counter.day, "orders", len(orders),
                      "reloads", counter.activations-1, flush=True)
        require(not counter.pos and not counter.due and len(list(counter.ledger.parent.glob("*.json"))) == stop-start,
                "unsettled or missing file")
    return pd.DataFrame(sessions), orders, fills


def run(output=OUT, counter_type=TimerCounter):
    require(__debug__, "assertions required")
    output.mkdir(parents=True, exist_ok=True)
    codes = pd.read_csv(BASE/"members.csv", dtype=str).original.dropna().tolist()
    require(counter_type.load_script().STOCKS == codes == sorted(pd.read_csv(HERE/"original105.csv", dtype=str).code),
            "universe mismatch")
    cached = market_cache(codes, output)
    require(len(cached[0]) == 106 and len(cached[1]) == 1437, "cache mismatch")
    print("audited", len(cached[0]), cached[1][0], cached[1][-1], flush=True)
    market = assemble_pool("original", codes, cached[0], cached[1])
    actual = replay(market, output, counter_type)
    daily = actual[0]
    daily.to_csv(output/"sessions.csv", index=False)
    # Reference transactions are first accessed after the simulation and settlement.
    rules = get(ROOT/"v244", "risk").query("pool == 'original' and rule == 'strict' and age == 2 and rest == 10")
    require(len(rules) == 1, "ambiguous baseline")
    benchmark = verify(market, rules.iloc[0])
    log = get(folder("original", "strict", 2, 10), "minutes")
    fields = ["day", "mode", "left", "picks", "exposure", "refill", "orders", "fills"]
    pd.testing.assert_frame_equal(daily[fields], log[fields], check_dtype=False, check_exact=True)
    require((daily.set_index("day").cash-benchmark[0].cash).abs().max() < 1e-6, "daily cash difference")
    old = get(ROOT/"v253", "sessions")
    fields = ["day", "cancels", "splits"]
    pd.testing.assert_frame_equal(daily[fields], old[fields], check_dtype=False, check_exact=True)
    check_rows(actual[1], benchmark[2], list(benchmark[2]))
    check_rows(actual[2], benchmark[1], list(benchmark[1]))
    require(len(daily) == 1105 and daily.orders.sum() == 554 and daily.fills.sum() == 560
            and daily.cancels.sum() == 44 and daily.unknown.sum() == 554, "unexpected totals")
    totals = summary_for(daily)
    totals.to_csv(output/"timer.csv", float_format="%.6f")
    print(totals.to_string(), flush=True)
    print("matched", daily.iloc[-1].cash, daily.reloads.sum(), daily.pulses.sum(), daily.reads.sum())


if __name__ == "__main__":
    run()
