# -*- coding: utf-8 -*-
# 离线模拟 python Stragety/Impulse/check_partial282.py。只读取本机免费1分钟缓存，见V282.md。
# 复现V281原105股连续账户。每条分支只在一个买入首批内跨分钟一次，跟踪至共同结清。
from collections import defaultdict, namedtuple
from copy import deepcopy
from datetime import timedelta
import json

import pandas as pd

from capital_core import BASE
from check_qmt253 import Counter, HERE
from check_timer280 import check_rows, clock
from check_window281 import WindowCounter, model
from execution_review_core import check_order, folder, get, verify
from main_data import ROOT
from observation_core import require
from selection_core import assemble_pool, market_cache


OUT = ROOT/"v282"
Order = namedtuple("Order", "date minute code side submit limit qty price fee cash")
Trade = namedtuple("Trade", "date code start minute qty price fee detail")
KEEP = ("day", "positions", "idle", "mode", "left", "targets", "anchor", "confirmed", "locks")


def gap(before, after):
    return sorted(set(before)-set(after))


def holdings(pos):
    return " ".join(f"{code}={pos[code]}" for code in sorted(pos))


def audit_orders(m, orders, trades):
    legs = defaultdict(list)
    for trade in trades:
        legs[trade.code, trade.start].append(trade)
    keys = set()
    for order in orders:
        key = (order.code, order.minute)
        require(key not in keys, "duplicate order")
        keys.add(key)
        check_order(order, legs.pop(key, []), m, 2, 10, "strict")
    require(not legs, "unmatched fills")


class BranchCounter(Counter):
    """Adapt the V253 in-memory market tables to the V281 timer and simulated submission interface."""
    load_script = staticmethod(model)

    def __init__(self, market):
        super().__init__(self.load_script(), market)
        self.calendar = market.days.strftime("%Y%m%d").tolist()
        self.history = {c: list(zip(market.close[:, j].tolist(), market.reference[:, j].tolist(),
                                    market.amount.iloc[:, j].tolist())) for j, c in enumerate(market.codes)}
        self.model.observed_at = lambda: self.now

    def seed(self, prior):
        return dict(prior=deepcopy(prior), cash=self.cash, pos=self.pos.copy(), due=self.due.copy(),
                    confirmed=self.model.CONFIRMED_SHARES.copy())

    def restore(self, seed):
        self.cash = seed["cash"]
        self.pos = seed["pos"].copy()
        self.due = seed["due"].copy()
        self.model.CONFIRMED_SHARES = seed["confirmed"].copy()
        return deepcopy(seed["prior"])

    def read_state(self):
        return json.loads(self.saved)

    def delay(self):
        require(not self.delayed and self.t == self.start, "unexpected clock change")
        self.now += timedelta(seconds=1)
        self.delayed = True

    def save(self, data):
        super().save(data)
        if self.cut == 0 and not self.delayed and self.t == self.start and any(
                o["start"] == self.t and o["side"] == 1 for o in data["orders"].values()):
            self.delay()

    def submit(self, op, kind, account, symbol, price_type, price, qty, name, quick, key, context):
        WindowCounter.submit(self, op, kind, account, symbol, price_type, price, qty, name, quick, key, context)
        if self.t == self.start and op == 23:
            self.sent.append(key)
            if len(self.sent) == self.cut:
                self.delay()

    def verify_omissions(self, orders, missing):
        require(not any(o.code in missing and o.side == 1 for o in orders), "unexpected same-day resend")

    def second(self, minute):
        return 59 if minute == self.start and self.cut is not None else 3

    def verify_crossings(self, misses):
        require(len(misses) == 1, "unexpected number of interruptions")

    def step(self, i, prior, cut=None):
        self.cut = cut
        self.delayed = False
        self.start = None
        self.sent = []
        self.reset(i)
        q = self.model
        self.t = 33
        self.prior_dates = self.calendar[i-20:i]
        self.prior = {c: self.history[c][i-20:i] for c in self.m.codes}
        self.now = clock(self.calendar[i], 33, 3)
        state = q.open_day(self, prior, self.calendar[i])
        require(state["positions"] == self.pos and state["idle"] == 0, "wrong opening")
        initial = self.cash
        self.start = q.start_buy(state)
        for key in ("prior", "dates", "snapshot"):
            del state[key]
        if set(state["targets"]) != set(self.pos) or state["refill"]:
            for t in range(40, 113):
                self.notify(t)
                self.now = clock(self.calendar[i], t, self.second(t))
                q.live_step(self, state, t)
                state = self.read_state()
                require(not state["halt"] and state["positions"] == self.pos, "unbalanced "+self.day)
                end = self.start+19 if state["targets"] else 99
                if t >= end and not q.outstanding(state):
                    break
        require(not q.outstanding(state) and not self.events and not self.router.live, "pending at close")
        require(set(state["orders"]) == set(self.orders), "unresolved local order")
        misses = state.get("window_misses", [])
        if cut is not None:
            require(self.delayed and misses and len(self.sent) == cut, "cut not applied")
            self.verify_crossings(misses)
            require(misses[0]["entered"] == self.sent and misses[0]["unsent"], "incorrect interruption")
        else:
            require(not self.delayed and not misses, "unexpected interruption")
        result = self.router.close(initial)
        orders = [Order(*o) for o in result[0]]
        trades = [Trade(*f) for f in self.router.trades]
        audit_orders(self.m, orders, trades)
        require(abs(self.cash-result[1]) < 1e-6 and self.cash >= -1e-6, "cash mismatch")
        first = [o for o in orders if o.minute == self.start and o.side == 1]
        missing = misses[0]["unsent"] if misses else []
        self.verify_omissions(orders, missing)
        value = sum(self.m.close[i, self.indices[k]]*v for k, v in self.pos.items())
        targets = state["targets"]
        stage = "entry" if targets and not (prior and prior["left"]) else "hold"
        if state["refill"]:
            stage = "add"
        return dict(day=self.day, mode=state["mode"], left=state["left"], picks=" ".join(targets),
                    exposure=state["exposure"], refill=int(state["refill"]), phase=stage, minute=self.start,
                    orders=orders, fills=trades, first=first, missed=missing, cancels=len(self.cancels),
                    pos=self.pos.copy(), cash=self.cash, due=sum(self.due.values()), market=float(value),
                    target=set(targets), prior={k: deepcopy(state[k]) for k in KEEP},
                    settled=not self.pos and not self.due and not targets)


def baseline(counter):
    paths = {}
    seeds = {}
    old = None
    a = counter.calendar.index("20220104")
    b = counter.calendar.index("20260728")
    for i in range(a, b+1):
        seed = counter.seed(old)
        row = counter.step(i, old)
        paths[i] = row
        if row["first"]:
            seeds[i] = seed
        old = row["prior"]
    require(len(paths) == 1105 and paths[b]["settled"], "incomplete baseline")
    rules = get(ROOT/"v244", "risk").query("pool == 'original' and rule == 'strict' and age == 2 and rest == 10")
    checked = verify(counter.m, rules.iloc[0])
    old_daily = get(ROOT/"v281", "sessions").set_index("day")
    log = get(folder("original", "strict", 2, 10), "minutes").set_index("day")
    for row in paths.values():
        day = row["day"]
        require(all(log.at[day, k] == row[k] for k in ("mode", "left", "picks", "refill", "exposure")),
                "target mismatch "+day)
        require(abs(row["cash"]-checked[0].at[day, "cash"]) < 1e-6
                and abs(row["cash"]-old_daily.at[day, "cash"]) < 1e-6
                and abs(row["market"]+row["cash"]+row["due"]-checked[0].at[day, "nav"]) < 1e-5,
                "incorrect assets "+day)
        require(old_daily.at[day, "cancels"] == row["cancels"], "cancel mismatch")
    for label, expected in (("orders", checked[2]), ("fills", checked[1])):
        check_rows([tuple(o) for row in paths.values() for o in row[label]], expected, list(expected))
    print("baseline matches", len(paths), "days", len(seeds), "buy mornings", flush=True)
    return paths, seeds


def branch(counter, base, seed, start, cut):
    old = counter.restore(seed)
    scenario = {}
    for i in range(start, max(base)+1):
        current = counter.step(i, old, cut if i == start else None)
        earlier = base[i]
        require(all(earlier[k] == current[k] for k in ("mode", "picks", "exposure", "left")),
                "signal changed "+current["day"])
        scenario[i] = current
        if i == start:
            require(current["first"] == earlier["first"][:cut], "first orders changed")
            missing = [o.code for o in earlier["first"][cut:]]
            require(current["missed"] == missing, "omitted names changed")
        if earlier["settled"] and current["settled"]:
            break
        old = current["prior"]
    return scenario

def restored(base, path):
    first = min(path)
    old = base[first]
    row = path[first]
    missing = set(gap(old["pos"], row["pos"])) & old["target"]
    following = path[first+1]
    wanted = missing & following["target"]
    regained = wanted & set(following["pos"])
    qty_equal = {k for k in regained if following["pos"][k] == base[first+1]["pos"].get(k)}
    waiting = set(missing)
    recovered = {}
    for i in range(first+1, max(path)+1):
        waiting &= path[i]["target"]
        for code in waiting & set(path[i]["pos"]):
            recovered[code] = i-first
        waiting -= set(recovered)
    return dict(lost=len(missing), still_target=len(wanted), recovered=len(regained), same_qty=len(qty_equal),
                lost_codes=" ".join(sorted(missing)), not_back=" ".join(sorted(wanted-regained)),
                back_before_exit=len(recovered), longest_wait=max(recovered.values(), default=0),
                next_same_positions=int(following["pos"] == base[first+1]["pos"]))


def shortfalls(base, path, codes):
    """Trace underweights only while original shares are still held. Selling both is not catching up."""
    start = min(path)
    first = base[start]["pos"]
    changed = path[start]["pos"]
    gaps = {k: n-changed.get(k, 0) for k, n in first.items() if n > changed.get(k, 0)}
    result = []
    for code, size in sorted(gaps.items()):
        days = 0
        caught = ""
        unchanged = True
        last = ""
        for i, item in path.items():
            qty = base[i]["pos"].get(code, 0)
            if not qty:
                break
            days += 1
            last = item["day"]
            diff = qty-item["pos"].get(code, 0)
            unchanged = unchanged and diff == size
            if not caught and diff <= 0:
                caught = last
        result.append(dict(day=base[start]["day"], code=code, unsent=code in codes,
                           deficit=size, held_days=days, last_held=last,
                           restored_on=caught, gap_constant=unchanged))
    return result


def describe(base, path, cut):
    start = min(path)
    end = max(path)
    ref = base[start]
    row = path[start]
    metrics = restored(base, path)
    def count(sequence, field):
        return sum(len(sequence[j][field]) for j in path)
    def stranded(sequence):
        return sum(len(gap(sequence[j]["pos"], sequence[j]["target"])) for j in path)
    def last_held(sequence):
        dates = [j for j in path if sequence[j]["pos"]]
        return max(dates, default=start-1)
    def absent(sequence):
        return sum(len(gap(sequence[j]["target"], sequence[j]["pos"])) for j in path)
    settled = base[end]["settled"] and path[end]["settled"]
    change = path[end]["cash"]-base[end]["cash"] if settled else None
    return dict(day=row["day"], phase=ref["phase"], mode=ref["mode"], minute=ref["minute"],
                size=len(ref["first"]), sent=cut, unsent=" ".join(row["missed"]),
                base_pos=holdings(ref["pos"]), delayed_pos=holdings(row["pos"]),
                cash_diff=row["cash"]-ref["cash"], market_diff=row["market"]-ref["market"],
                next_base=holdings(base[start+1]["pos"]), next_delayed=holdings(path[start+1]["pos"]),
                missing_diff=absent(path)-absent(base), stranded_diff=stranded(path)-stranded(base),
                last_held_shift=last_held(path)-last_held(base), order_diff=count(path, "orders")-count(base, "orders"),
                fill_diff=count(path, "fills")-count(base, "fills"), end=path[end]["day"], settled=settled,
                base_cash=base[end]["cash"], delayed_cash=path[end]["cash"], cash_at_exit_diff=change,
                **metrics)


def report(data):
    summaries = []
    for group, frame in (("one", data[data.sent == 1]), ("none", data[data.sent == 0]),
                         ("partial", data[data.sent > 0]), ("all", data)):
        for name, subset in [("total", frame), *list(frame.groupby(["phase", "mode"]))]:
            if subset.empty:
                continue
            due = subset[subset.still_target > 0]
            change = subset.cash_at_exit_diff.dropna()
            summaries.append(dict(group=group, phase=name[0] if isinstance(name, tuple) else name,
                                  mode=name[1] if isinstance(name, tuple) else "both",
                                  cases=len(subset), days=subset.day.nunique(), loss_cases=(subset.lost > 0).sum(),
                                  due_cases=len(due), back_cases=(due.recovered == due.still_target).sum(),
                                  lost=subset.lost.sum(), due=subset.still_target.sum(), back=subset.recovered.sum(),
                                  same_qty=subset.same_qty.sum(), recovered_later=subset.back_before_exit.sum(),
                                  next_equal=subset.next_same_positions.sum(),
                                  larger_stranded=(subset.stranded_diff > 0).sum(),
                                  exit_shift=(subset.last_held_shift != 0).sum(), settled=len(change),
                                  worse=(change < -1e-6).sum(), better=(change > 1e-6).sum(),
                                  minimum=change.min(), median=change.median(), maximum=change.max()))
    return pd.DataFrame(summaries)


def run():
    require(__debug__, "assertions required")
    OUT.mkdir(exist_ok=True, parents=True)
    codes = pd.read_csv(BASE/"members.csv", dtype=str).original.dropna().tolist()
    require(codes == model().STOCKS == sorted(pd.read_csv(HERE/"original105.csv", dtype=str).code), "pool")
    cached = market_cache(codes, OUT)
    require(len(cached[0]) == 106 and len(cached[1]) == 1437, "coverage")
    print("audited", len(cached[0]), cached[1][0], cached[1][-1], flush=True)
    market = assemble_pool("original", codes, cached[0], cached[1])
    counter = BranchCounter(market)
    original = baseline(counter)
    base = original[0]
    records = []
    detail = []
    adds = []
    for start, seed in original[1].items():
        for cut in range(len(base[start]["first"])):
            try:
                path = branch(counter, base, seed, start, cut)
                row = describe(base, path, cut)
                records.append(row)
                if row["phase"] == "add":
                    for gap_row in shortfalls(base, path, path[start]["missed"]):
                        adds.append(dict(sent=cut, **gap_row))
                for i, outcome in path.items():
                    detail.append(dict(day=row["day"], sent=cut, asof=outcome["day"],
                                       original=holdings(base[i]["pos"]), changed=holdings(outcome["pos"]),
                                       stock_value=outcome["market"], cash=outcome["cash"], due=outcome["due"],
                                       orders=len(outcome["orders"]), fills=len(outcome["fills"]),
                                       cash_diff=outcome["cash"]-base[i]["cash"],
                                       value_diff=outcome["market"]-base[i]["market"]))
            except Exception:
                print("failure", base[start]["day"], cut, counter.day, counter.t, flush=True)
                raise
        if len(records) % 25 < 5:
            print("tested", len(records), "through", base[start]["day"], flush=True)
    frame = pd.DataFrame(records)
    require(not frame.duplicated(["day", "sent"]).any() and
            len(frame) == sum(len(d["first"]) for d in base.values()), "missing branch")
    summary = report(frame)
    pd.DataFrame(adds).to_csv(OUT/"adds.csv", index=False)
    pd.DataFrame(detail).to_csv(OUT/"daily.csv", index=False, float_format="%.6f")
    frame.to_csv(OUT/"cases.csv", index=False, float_format="%.6f")
    summary.to_csv(OUT/"summary.csv", index=False, float_format="%.6f")
    print(summary[summary.phase == "total"].to_string(index=False))


if __name__ == "__main__":
    run()
