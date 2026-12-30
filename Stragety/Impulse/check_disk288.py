# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_disk288.py。V288.md。替身行情，临时目录实写本机模拟账和网页。
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from check_paper288 import Market, OUT, WithBook, evidence, inspect_order, model
from check_timer280 import TimerCounter, filesystem
from observation_core import require
from selection_core import assemble_pool, market_cache


class Disk(WithBook):
    get_market_data_ex = TimerCounter.get_market_data_ex
    get_trading_dates = TimerCounter.get_trading_dates

    def __init__(self, m, root):
        super().__init__(m, model())
        self.fs = filesystem(root)
        self.calendar = self.dates
        self.indices = self.idx
        self.daily_frames = {
            c: pd.DataFrame(dict(close=m.close[:, j], preClose=m.reference[:, j],
                                 amount=m.amount.iloc[:, j].to_numpy()), index=self.calendar)
            for j, c in enumerate(m.codes)}
        self.reloads = 0
        self.attach()

    def attach(self):
        fresh = model()
        fresh.os = self.fs
        fresh.ACTIONS = self.q.ACTIONS.copy()
        fresh._log = lambda message: None
        fresh.observed_at = lambda: self.now
        self.q = fresh
        self.model = fresh
        self.q.init(self)

    def prepare(self, i):
        super().prepare(i)
        self.today = self.dates[i]
        self.warmed = False
        self.ledger = Path(self.q.path_for(self.today))
        self.html = self.ledger.with_suffix(".html")
        require(not self.ledger.exists(), "unexpected paper day")

    def read(self):
        state = json.loads(self.ledger.read_bytes())
        require(state["day"] == self.today and state["run"] == "PAPER", "paper state only")
        return state

    def session(self, i):
        self.prepare(i)
        self.pulse(6)
        self.pulse(33)
        self.state = self.read()
        previous = set()
        before = self.reloads
        for t in range(40, 112):
            if self.state["done"] or self.state["halt"]:
                break
            self.pulse(t)
            self.state = self.read()
            keys = set(self.state["orders"])
            if keys != previous:
                require(previous < keys, "lost order")
                self.attach()
                self.pulse(t)
                require(self.read() == self.state, "repeat after restart")
                self.reloads += 1
            previous = keys
        s = self.state
        require(s["done"] and not s["halt"] and not s["missed"] and not self.q.outstanding(s), "unfinished day")
        raw = self.html.read_text(encoding="utf8")
        require(raw == self.q.paper_page(s) and "本日结束" in raw and "<script" not in raw.lower(), "stale page")
        batches = len(set(o["start"] for o in s["orders"].values()))
        require(self.reloads-before == batches, "missed a restart")
        return s


def run():
    require(__debug__, "assertions required")
    codes = model().STOCKS
    folder = OUT/"disk"
    folder.mkdir(parents=True, exist_ok=True)
    cached = market_cache(codes, folder)
    require(len(cached[0]) == 106 and len(cached[1]) == 1437, "coverage")
    print("audited", len(cached[0]), cached[1][0], cached[1][-1], flush=True)
    m = assemble_pool("original", codes, cached[0], cached[1])
    expected = pd.read_csv(OUT/"sessions.csv", keep_default_na=False).set_index("day")
    events = []
    orders = []
    fills = []
    with TemporaryDirectory() as tmp:
        desk = Disk(m, Path(tmp))
        for i in range(desk.dates.index("20220104"), desk.dates.index("20260728")+1):
            s = desk.session(i)
            day = desk.iso[i]
            base = expected.loc[day]
            require(base["mode"] == s["mode"] and base.left == s["left"] and base.picks == " ".join(s["targets"])
                    and base.refill == s["refill"] and abs(base.cash-s["cash"]) < 1e-6
                    and abs(base.due-sum(s["due"].values())) < 1e-6 and base.calls == len(s["orders"])
                    and base.reads+1 == desk.reads, "disk differs "+day)
            for o in sorted(s["orders"].values(), key=lambda o: (o["start"], o["code"])):
                checked = inspect_order(m, i, o, s, True)
                orders.append(checked[0])
                fills.extend(checked[1])
            events.append(dict(day=day, orders=len(s["orders"]), batches=len({o["start"] for o in s["orders"].values()}),
                               bytes_json=desk.ledger.stat().st_size, bytes_html=desk.html.stat().st_size,
                               calls=desk.reads, observed=len(evidence(s, day, True))))
            if day in ("2026-01-12", "2026-04-10", "2022-08-19"):
                text = desk.html.read_text(encoding="utf8")
                text = text.replace("<main>", "<main><aside>历史演练　时间和五档均为构造数据，未发生实际交易</aside>")
                (OUT/("demo_"+day+".html")).write_text(text, encoding="utf8")
            if len(events) % 100 == 0 or len(events) in (1, 25):
                print("verified", len(events), day, "batches", desk.reloads, flush=True)
        require(not desk.state["positions"] and not desk.state["due"] and len(events) == 1105, "end")
        for suffix in ("*.html", "*.json"):
            require(len(list(desk.ledger.parent.glob(suffix))) == 1105, "missing files")
        require(not list(desk.ledger.parent.glob("*.tmp")), "incomplete save")
    for rows, name in ((orders, "orders"), (fills, "fills")):
        ref = pd.read_csv(OUT/(name+".csv"), dtype={"code": str})
        pd.testing.assert_frame_equal(pd.DataFrame(rows), ref, check_dtype=False, rtol=0., atol=1e-6)
    results = pd.DataFrame(events)
    results.to_csv(OUT/"disk.csv", index=False)
    print("matched", len(events), len(orders), len(fills), desk.reloads, results.observed.sum(), flush=True)


if __name__ == "__main__":
    run()
