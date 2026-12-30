# -*- coding: utf-8 -*-
# 离线 python Stragety/Impulse/check_observe286.py。V286.md。
# 复放V284观察路径，独立核对观察文件，以V244连续账户首批比对固定金额试算。无行情服务或交易调用。
from collections import defaultdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import pandas as pd

from check_drill276 import inputs
from check_resume284 import model
from check_timer280 import clock, filesystem
from execution_review_core import folder, get, verify
from listing_core import release
from main_data import ROOT
from observation_core import require
from review_observe286 import review
from selection_core import assemble_pool, market_cache


OUT = ROOT/"v286"


def forbidden(*args, **kwargs):
    raise AssertionError("unexpected trading or external read")


class Observe:
    do_back_test = False

    def __init__(self, market, tmp):
        self.m = market
        self.dates = market.days.strftime("%Y%m%d").tolist()
        self.history = {c: list(zip(market.close[:, j].tolist(), market.reference[:, j].tolist(),
                                    market.amount.iloc[:, j].tolist())) for j, c in enumerate(market.codes)}
        self.q = model()
        self.q.os = filesystem(tmp)
        self.q.passorder = forbidden
        self.q.cancel = forbidden
        self.q.get_trade_detail_data = forbidden
        self.q._log = lambda message: None
        self.q.observed_at = lambda: self.now
        self.q.history_at = self.history_at
        self.q.snapshot = self.snapshot
        self.q.publish_result = lambda state: None
        self.q.load_last = lambda day: self.saved
        self.q.save = self.save
        self.saved = None

    def is_last_bar(self):
        return True

    def history_at(self, context, day):
        require(context is self and day == self.dates[self.i] and self.t == 33, "calendar")
        return self.dates[self.i-20:self.i], {c: self.history[c][self.i-20:self.i] for c in self.q.CODES}

    def snapshot(self, context, names, day, minute, observed_ticks=None):
        require(context is self and day == self.dates[self.i] and
                minute == {33: 30, 40: 38, 41: 39, 42: 39, 60: 58}[self.t], "quote label")
        return inputs(self.q, self.m, self.i, minute, names)

    def save(self, state):
        require(state["run"] == "OBSERVE" and not state["orders"] and not state["positions"], "wrong mode")
        self.saved = state

    def record(self, day, path):
        self.i = self.dates.index(day)
        self.q._RUNTIME["warm"] = day
        for t in (33, 40, 41, 42, 60):
            self.t = t
            self.now = clock(day, t, 3)
            self.q.cycle(self, self.now)
        require(self.saved["day"] == day, "record missing")
        raw = json.dumps(self.saved, allow_nan=False, ensure_ascii=False, sort_keys=True)
        path.write_bytes(raw.encode("utf8"))
        self.saved = json.loads(raw)


def compare(info, day, orders, holdings):
    names = info["targets"]
    simulated = orders[(orders.date == day) & (orders.side == 1)]
    require(not simulated.empty, "no first orders "+day)
    start = int(simulated.minute.min())
    first = simulated[simulated.minute == start].set_index("code")
    require(set(first.index) <= set(names), "unmatched order "+day)
    rows = []
    for code in names:
        fixed = info["trial"][code]
        present = code in first.index
        submit = int(first.at[code, "submit"]) if present else 0
        rows.append(dict(day=day, mode=info["mode"], rotation=info["rotation"], start=start, code=code,
                         held_open=holdings[code], preview=fixed["qty"], initial=submit,
                         delta=fixed["qty"]-submit, fixed_limit=fixed["limit"]/100,
                         limit=first.at[code, "limit"] if present else None,
                         bought_today=int(simulated.loc[simulated.code == code, "qty"].sum())))
    return rows


def analyze(observations, log, verified, m):
    orders = verified[2]
    days = m.days.strftime("%Y-%m-%d").tolist()
    indices = {c: j for j, c in enumerate(m.codes)}
    holdings = defaultdict(int)
    sessions = []
    comparisons = []
    for i, info in enumerate(observations):
        row = log.iloc[i]
        day = row.day
        require(day.replace("-", "") == info["day"] and row.picks.split() == info["targets"]
                and row["mode"] == info["mode"] and row.left == info["left"], "decision differs "+day)
        index = m.days.get_loc(day)
        for code, quantity in holdings.items():
            factor = float(m.split[index, indices[code]])
            if quantity and factor != 1:
                holdings[code] += release(code, day, factor, quantity, days)[1]
        if info["fresh"] and info["trial"] is not None:
            comparisons.extend(compare(info, day, orders, holdings))
        sessions.append(dict(day=day, mode=info["mode"], left=info["left"], signal=info["fresh"],
                             exits=len(info["exits"]), rotation=info["rotation"], refill=info["refill"],
                             actual_refill=row.refill, preview=bool(info["trial"]), outside=info["outside"],
                             revised=info["revisions"], drills=info["drills"], book_unknown=info["missing_book"],
                             issues=" ".join(info["issues"])))
        require(not info["changed"], "repeated same source differed")
        for o in orders.loc[orders.date == day].itertuples():
            holdings[o.code] += o.qty
            require(holdings[o.code] >= 0, "negative holdings")
        actual = sum(n*m.close[index, indices[c]] for c, n in holdings.items() if n)
        balance = verified[0].loc[day]
        require(abs(actual+balance.cash+balance.due-balance.nav) < 1e-5, "positions mismatch "+day)
    require(not any(holdings.values()), "shares at end")
    return pd.DataFrame(sessions), pd.DataFrame(comparisons)


def run():
    require(__debug__, "assertions needed")
    OUT.mkdir(exist_ok=True, parents=True)
    codes = model().STOCKS
    cached = market_cache(codes, OUT)
    require(len(cached[0]) == 106 and len(cached[1]) == 1437, "coverage")
    print("audited", len(cached[0]), cached[1][0], cached[1][-1], flush=True)
    m = assemble_pool("original", codes, cached[0], cached[1])
    rules = get(ROOT/"v244", "risk").query("pool == 'original' and rule == 'strict' and age == 2 and rest == 10")
    require(len(rules) == 1, "baseline")
    daily = verify(m, rules.iloc[0])
    log = get(folder("original", "strict", 2, 10), "minutes")
    require(len(log) == 1105 and log.day.iloc[0] == "2022-01-04" and log.day.iloc[-1] == "2026-07-28", "dates")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        desk = Observe(m, root)
        archive = OUT/"historical_only.zip"
        with ZipFile(archive, "w", compression=ZIP_DEFLATED, compresslevel=1) as bundle:
            for i, day in enumerate(log.day):
                label = day.replace("-", "")
                path = root/(label+".json")
                desk.record(label, path)
                bundle.write(path, arcname=path.name)
                if (i+1) % 250 == 0:
                    print("recorded", i+1, day, flush=True)
        result = analyze(review(root), log, daily, m)
    sessions = result[0]
    pairs = result[1]
    require(len(sessions) == 1105 and sessions.signal.sum() == 47 and sessions.rotation.sum() == 5, "scope")
    sessions.to_csv(OUT/"sessions.csv", index=False)
    pairs.to_csv(OUT/"pairs.csv", index=False, float_format="%.2f")
    print(sessions.drop(columns=["day","mode","issues","left"]).sum())
    print(pairs.groupby("rotation").delta.agg(["size", lambda x: (x == 0).sum(), "min","max"]))
    print("opening", pairs.held_open.value_counts().to_dict())


if __name__ == "__main__":
    run()
