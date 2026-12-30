# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_paper288.py。离线验证V288只读模拟，见V288.md。
# 输入仅为前20日及指定的已结束分钟、当日参考价、已核权益。之后对照V244和V284。
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from check_timer280 import FIELDS, clock
from delayed_core import match
from execution_review_core import folder, get, limit_at, verify
from listing_core import release
from main_data import ROOT
from observation_core import require
from selection_core import assemble_pool, market_cache


OUT = ROOT/"v288"
SCRIPT = "310a26639b35c0d9ec9c12577ff7346793e0320eeb0bce8053d443aaa6dffffb"
KEYS = ["date", "minute", "code", "side"]


def model():
    path = Path(__file__).resolve().parents[1]/"MyPy-Q"/"QMT_宽基脉冲_v288_只读模拟.py"
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    require(sha256(raw).hexdigest() == SCRIPT, "wrong paper script")
    spec = importlib.util.spec_from_file_location("paper288", path)
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    require(q.NAME == "Impulse288" and q.MODE == "PAPER" and q.INITIAL_CASH == 50000, "not paper")
    return q


class Frame(SimpleNamespace):
    def __len__(self):
        return len(self.index)


class Market:
    do_back_test = False

    def __init__(self, m, q):
        self.m = m
        self.q = q
        self.dates = m.days.strftime("%Y%m%d").tolist()
        self.iso = m.days.strftime("%Y-%m-%d").tolist()
        self.idx = {c: j for j, c in enumerate(m.codes)}
        self.history = {c: list(zip(m.close[:, j].tolist(), m.reference[:, j].tolist(),
                                    m.amount.iloc[:, j].tolist())) for j, c in enumerate(m.codes)}
        self.state = None
        self.reads = 0
        q.observed_at = lambda: self.now
        q._log = lambda message: None
        q.save = self.save
        q.load_last = lambda day: self.state
        q.history_at = self.history_at
        q.init(self)

    def save(self, state):
        require(state["day"] == self.dates[self.i] and state["run"] == "PAPER", "ledger")
        self.state = state

    def run_time(self, name, frequency, start, venue):
        require(name == "pulse_timer" and frequency == "3nSecond" and venue == "SH", "timer")

    def is_last_bar(self):
        return True

    def history_at(self, context, day):
        require(context is self and day == self.dates[self.i] and self.t == 33 and self.i >= 20, "history")
        return self.dates[self.i-20:self.i], {c: self.history[c][self.i-20:self.i] for c in self.q.CODES}

    def get_market_data_ex(self, fields, symbols, period, start_time, end_time, count, dividend_type,
                           fill_data, subscribe):
        require(period == "1m" and subscribe and count == -1 and dividend_type == "none"
                and not fill_data and not fields, "market input")
        day = self.dates[self.i]
        if self.t == 6:
            require(start_time == day+"093000" and end_time == day+"093500", "warm-up")
            return {}
        label = 30 if self.t == 33 else self.t-2
        require(start_time == end_time == self.q.stamp(day, label) and label <= self.t-2, "future or stale label")
        result = {}
        self.reads += 1
        for symbol in symbols:
            j = self.idx[symbol[:6]]
            bar = dict(zip(FIELDS, self.m.bars[self.i, label, j].tolist()))
            result[symbol] = Frame(index=[end_time], iloc=[bar])
        return result

    def get_full_tick(self, symbols):
        return {s: dict(lastClose=float(self.m.reference[self.i, self.idx[s[:6]]])) for s in symbols}

    def prepare(self, i):
        self.i = i
        self.reads = 0
        require(self.q.sell_rate(self.dates[i]) == float(self.m.sell_tax[i]), "historical rate")
        # Only same-day ex events already in the local cache. The five-day credit is a simulation assumption.
        for code, n in (self.state or {}).get("positions", {}).items():
            j = self.idx[code]
            split = float(self.m.split[i, j])
            cash = float(self.m.div[i, j])*n
            if split == 1 and not cash:
                continue
            first = self.dates[i]
            extra = 0
            if split != 1:
                event = release(code, self.iso[i], split, n, self.iso)
                first = event[0].replace("-", "")
                extra = event[1]
            paid = self.dates[i+5] if cash else self.dates[i]
            self.q.ACTIONS[self.dates[i], code] = (n, float(self.m.reference[i, j]), extra, first, cash, paid)

    def pulse(self, t):
        self.t = t
        self.now = clock(self.dates[self.i], t, 3)
        self.q.pulse_timer(self)
        require("error" not in self.q._RUNTIME, str(self.now)+" "+str(self.q._RUNTIME.get("error")))

    def session(self, i):
        self.prepare(i)
        self.pulse(6)
        self.pulse(33)
        for t in range(40, 112):
            if self.state["done"] or self.state["halt"]:
                break
            self.pulse(t)
        self.state = json.loads(json.dumps(self.state, allow_nan=False, sort_keys=True))
        s = self.state
        require(s["done"] and s["day"] == self.dates[i] and not s["halt"] and not s["missed"]
                and not self.q.outstanding(s), "incomplete "+self.dates[i]+" "+s["halt"])
        return s


class WithBook(Market):
    def get_full_tick(self, symbols):
        values = super().get_full_tick(symbols)
        if self.t < 40:
            return values
        for key in symbols:
            j = self.idx[key[:6]]
            price = float(self.m.bars[self.i, self.t-2, j, 3])
            values[key].update(timetag=self.now.strftime("%Y%m%d %H:%M:%S"), lastPrice=price,
                               askPrice=[round(price+.01*n, 2) for n in range(1, 6)],
                               bidPrice=[round(price-.01*n, 2) for n in range(1, 6)],
                               askVol=[1, 2, 3, 4, 5], bidVol=[5, 4, 3, 2, 1], volume=1.)
        return values


def evidence(state, day, with_book):
    rows = []
    for key, batch in state["evidence"].items():
        minute = int(key)
        expected = (state["day"]+"%02d%02d00" % divmod(570+minute-2, 60))
        require(batch["label"] == expected and set(batch["quotes"]) == set(batch["books"]), "time or codes")
        for code, book in batch["books"].items():
            q = batch["quotes"][code]
            side = 1 if code in state["targets"] else -1
            require(book["side"] == side, "wrong direction")
            if with_book:
                require(book["status"] == "ok" and "depth" in book and book["lag"] == 0.
                        and book["minute_volume"] == q["volume"], "wrong synthetic book "+day+" "+code)
                require(book["depth"]["side"] == side and len(book["depth"]["levels"]) == 5, "depth")
            else:
                require(book["status"] == "unknown" and "depth" not in book, "invented book")
            rows.append(dict(date=day, minute=minute, code=code, side=side, label=expected,
                             limit_cents=book.get("limit"), status=book["status"],
                             capacity=int(q["volume"]*.01),
                             issued=any(state["orders"][v]["code"] == code for v in batch["issued"]),
                             examined=any(state["orders"][v]["code"] == code for v in batch["examined"])))
    return rows


def inspect_order(m, i, o, state, with_book):
    # Audit an already completed day against a separate matcher. No matching function is passed to the timer.
    start = o["start"]
    code = o["code"]
    j = m.codes.index(code)
    side = o["side"]
    request = state["evidence"][str(start)]
    require(o["key"] in request["issued"] and o["price_check"]["status"] == ("ok" if with_book else "unknown"), "book or intent")
    if with_book:
        require(o["depth_check"]["qty"] == o["qty"] and o["depth_check"]["limit"] == round(o["limit"]*100), "depth attached")
    require(request["quotes"][code]["volume"] == m.bars[i, start-2, j, 4], "volume")
    price = request["quotes"][code]["close"]
    require(limit_at(side, price, m.reference[i, j]) == o["limit"], "price")
    filled = 0
    gross = 0.
    fees = 0.
    details = []
    for t in range(start, start+11):
        bar = m.bars[i, t, j]
        item = state["evidence"][str(t+2)]
        require(o["key"] in item["examined"] and item["quotes"][code]["volume"] == bar[4], "wrong execution bar")
        chosen = match((o["key"], code, side, o["qty"]-filled, o["limit"]), bar,
                       m.reference[i, j], m.sell_tax[i], True, "strict")
        n = chosen[0]
        if n:
            px = chosen[1]
            gross += px*n
            total = max(5., gross*.0003)+gross*(.00152+(m.sell_tax[i] if side < 0 else 0.))
            record = o["deals"][str(t)]
            require(record[:2] == [n, px] and abs(record[2]-(total-fees)) < 1e-6, "detail differs")
            details.append(dict(date=m.days[i].strftime("%Y-%m-%d"), code=code, start=start,
                                minute=t, qty=n*side, price=px, fee=total-fees, detail=t+2))
            fees = total
            filled += n
        if t == start:
            require(o["cancel"] == (filled < o["qty"]), "partial flag")
        if filled == o["qty"] or t == start+10:
            require(o["closed"] == t+2, "terminal")
            break
    require(o["filled"] == o["final"] == filled and abs(gross-o["gross"]) < 1e-6
            and abs(fees-o["fees"]) < 1e-6 and len(details) == len(o["deals"]), "mismatch")
    row = dict(date=m.days[i].strftime("%Y-%m-%d"), minute=start, code=code, side=side, submit=o["qty"],
               limit=o["limit"], qty=filled*side, price=gross/filled if filled else 0., fee=fees,
               closed=o["closed"], slow=int(o["closed"] == start+12), attempts=len(details))
    return row, details

def simulate(m, with_book=False):
    desk = (WithBook if with_book else Market)(m, model())
    readings = []
    days = []
    orders = []
    fills = []
    prior_cash = desk.q.INITIAL_CASH
    prior_due = 0.
    previous = []
    for i in range(desk.dates.index("20220104"), desk.dates.index("20260728")+1):
        state = desk.session(i)
        today = desk.iso[i]
        readings.extend(evidence(state, today, with_book))
        positions = state["opening"].copy()
        cash = state["initial"]
        due = sum(state["due"].values())
        income = sum(x[4] for x in state["actions"].values())
        require(abs(prior_cash+prior_due+income-due-cash) < 1e-6, "wrong opening cash "+today)
        for o in sorted(state["orders"].values(), key=lambda v: (v["start"], v["code"])):
            result = inspect_order(m, i, o, state, with_book)
            r = result[0]
            orders.append(r)
            fills.extend(result[1])
            c = r["code"]
            positions[c] = positions.get(c, 0)+r["qty"]
            cash -= r["qty"]*r["price"]+r["fee"]
            require(positions[c] >= 0, "negative shares")
        require({k: n for k, n in positions.items() if n} == state["positions"], "closing position")
        require(abs(cash-state["cash"]) < 1e-6 and cash >= 0, "closing cash")
        prior_due = due
        prior_cash = cash
        value = sum(m.close[i, desk.idx[c]]*n for c, n in state["positions"].items())
        targets = state["targets"]
        days.append(dict(day=today, mode=state["mode"], left=state["left"], picks=" ".join(targets),
                         previous=" ".join(previous), rotation=bool(targets and set(previous)-set(targets)),
                         exposure=state["exposure"], refill=int(state["refill"]), cash=cash, due=due,
                         nav=cash+due+value, reads=desk.reads, calls=len(state["orders"]),
                         cancels=sum(int(o["cancel"]) for o in state["orders"].values()),
                         actions=len(state["actions"]), missed=len(set(targets)-set(state["positions"])),
                         stranded=len(set(state["positions"])-set(targets))))
        previous = targets[:]
    require(not desk.state["positions"] and not desk.state["due"] and not desk.state["targets"], "unsettled")
    return pd.DataFrame(days), pd.DataFrame(orders), pd.DataFrame(fills), pd.DataFrame(readings)


def compare(days, orders, verified):
    log = get(folder("original", "strict", 2, 10), "minutes")
    fields = ["day", "mode", "left", "picks", "refill", "exposure"]
    pd.testing.assert_frame_equal(log[fields], days[fields], check_exact=True, check_dtype=False)
    previous = days.set_index("day")
    reference = verified[2].copy()
    prior_scope = []
    for row in reference.itertuples():
        item = previous.loc[row.date]
        if row.side == 1:
            watched = row.code in item.picks.split() and (row.minute == 41 or row.minute == 60 and item.rotation)
        else:
            watched = row.code in item.previous.split() and row.code not in item.picks.split() and row.minute == 40
        prior_scope.append(watched)
    require(len(reference) == 554 and sum(prior_scope) == 501, "previous observation scope")
    reference["previous_scope"] = prior_scope
    cols = KEYS+["submit", "limit", "qty", "price", "fee"]
    joined = reference[cols+["previous_scope"]].merge(orders[cols+["closed"]], on=KEYS, how="outer",
                                                    suffixes=("_original", "_paper"), indicator=True,
                                                    validate="one_to_one")
    joined["same_request"] = joined.submit_original.eq(joined.submit_paper) & joined.limit_original.eq(joined.limit_paper)
    joined["same_fill"] = (joined.qty_original.eq(joined.qty_paper)
                           & (joined.price_original-joined.price_paper).abs().le(1e-7)
                           & (joined.fee_original-joined.fee_paper).abs().le(1e-7))
    days["cash_base"] = verified[0].cash.values
    days["cash_delta"] = days.cash-days.cash_base
    days["nav_delta"] = days.nav-verified[0].nav.values
    return joined


def coverage(joined, absent, present):
    fields = KEYS+["label", "capacity", "issued", "examined"]
    pd.testing.assert_frame_equal(absent[fields], present[fields], check_exact=True)
    samples = joined.loc[joined._merge.ne("right_only")].drop(columns="_merge")
    result = samples.merge(present, on=KEYS, how="left", validate="one_to_one")
    result["seen"] = (result.status.eq("ok") & result.limit_cents.eq((result.limit_original*100).round()))
    summary = result[KEYS+["submit_original", "limit_original", "qty_original", "previous_scope", "same_request",
                           "label", "limit_cents", "status", "issued", "examined", "seen"]]
    summary.to_csv(OUT/"observed.csv", index=False, float_format="%.6f")
    print("quote scope: synthetic", len(present), "matched", result.seen.sum(), "of", len(result))
    print("old missed", result.loc[~result.previous_scope.astype(bool)].groupby(["same_request","seen"]).size())


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    require(__debug__, "assertions required")
    codes = model().STOCKS
    cached = market_cache(codes, OUT)
    require(len(cached[0]) == 106 and len(cached[1]) == 1437, "coverage")
    print("audited", len(cached[0]), cached[1][0], cached[1][-1], flush=True)
    m = assemble_pool("original", codes, cached[0], cached[1])
    result = simulate(m)
    baseline = get(ROOT/"v244", "risk").query("pool == 'original' and rule == 'strict' and age == 2 and rest == 10")
    require(len(baseline) == 1, "baseline")
    verified = verify(m, baseline.iloc[0])
    simulated = simulate(m, True)
    for i in range(3):
        pd.testing.assert_frame_equal(result[i], simulated[i], check_exact=True)
    joined = compare(result[0], result[1], verified)
    coverage(joined, result[3], simulated[3])
    for table, name in zip((*result[:3], joined), ("sessions", "orders", "fills", "comparison")):
        table.to_csv(OUT/(name+".csv"), index=False, float_format="%.6f")
    print("days, orders, fills", [len(t) for t in result])
    print(result[0].iloc[-1].to_dict())
    print(joined.groupby(["previous_scope","_merge"], observed=True).same_request.agg(["size","sum"]))
    print("unmatched", joined._merge.value_counts().to_dict())
    print(joined[~joined.same_request].head(8).to_string(index=False))


if __name__ == "__main__":
    run()
