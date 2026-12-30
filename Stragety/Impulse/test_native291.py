# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_native291.py。见V291.md。
import ast
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import pandas as pd

from check_native291 import SOURCE, Terminal
from test_timer280 import fixture


class TestNativeCalendar(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        data = fixture()
        self.desk = Terminal(data, data.bars[:, :, 0], self.root)
        self.desk.prepare(20)
        self.q = self.desk.q

    def open(self):
        self.desk.pulse(6)
        self.desk.pulse(33)
        s = self.desk.read()
        self.assertEqual(s["mode"], "jump")
        self.assertEqual(s["left"], 2)
        return s["clock"]

    def finish(self):
        for t in range(40, 44):
            self.desk.pulse(t)
        s = self.desk.read()
        self.assertTrue(s["done"])
        self.assertEqual(list(s["positions"].values()), [900]*5)
        self.assertAlmostEqual(s["cash"], 4861.5316, places=6)
        return s

    def test_single_file(self):
        tree = ast.parse(SOURCE.read_text(encoding="utf8"), feature_version=(3, 6))
        self.assertFalse(any(isinstance(n, ast.ImportFrom) for n in ast.walk(tree)))
        imports = {v.name for n in ast.walk(tree) if isinstance(n, ast.Import) for v in n.names}
        self.assertLessEqual(imports, {"datetime", "json", "math", "os", "statistics", "sys", "threading"})
        calls = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        calls.update(n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute))
        self.assertFalse(calls & {"get_trade_detail_data", "passorder", "order_shares", "cancel",
                                  "ACCOUNT", "download_history_data", "subscribe_quote"})
        self.assertEqual(self.desk.ledger.parent, self.root/"Impulse291"/"PAPER")

    def test_prior_once_and_reload(self):
        c = self.open()
        self.assertTrue(c["qualified"])
        self.assertFalse(c["plain"])
        self.assertEqual(c["origin"]["source"], "ten")
        self.assertEqual(c["origin"]["initial"], [0])
        self.assertEqual(c["origin"]["minute"]["rows"][0]["count"], 241)
        self.desk.attach()
        self.desk.pulse(33)
        self.assertEqual(c, self.finish()["clock"])
        self.assertEqual(len(self.desk.lookups), 1)
        self.assertIn("共同新轮（以输入核实为前提）", self.desk.html.read_text(encoding="utf8"))

    def test_missing_open_auction_row(self):
        frame = self.desk.fund
        self.desk.fund = frame.loc[~frame.index.str.endswith("093000")]
        c = self.open()
        self.assertEqual(c["origin"]["source"], "ten")
        self.assertEqual(c["origin"]["minute"]["rows"][0]["count"], 240)

    def test_missing_one_minute(self):
        self.desk.fund = self.desk.fund.drop(self.desk.calendar[10]+"100000")
        c = self.open()
        self.assertEqual(c["origin"]["source"], "daily")
        self.assertEqual(c["origin"]["reason"], "missing")
        self.assertTrue(c["qualified"])
        self.finish()

    def test_no_optional_data(self):
        self.desk.daily_frames["510300"].pop("high")
        self.desk.fund = self.desk.fund.iloc[:0]
        c = self.open()
        self.assertEqual(c["before"], list(range(12)))
        self.assertFalse(c["qualified"])
        self.assertEqual(c["origin"]["reason"], "no_daily")
        self.finish()

    def test_price_conflict(self):
        self.desk.fund.loc[self.desk.calendar[17]+"100000", "high"] = 11.
        c = self.open()
        self.assertEqual(c["origin"]["source"], "none")
        self.assertEqual(c["origin"]["reason"], "conflict")
        self.assertTrue(c["fresh"])
        self.assertFalse(c["qualified"])
        self.assertIn("资料有冲突", self.desk.html.read_text(encoding="utf8"))
        self.finish()

    def test_duplicate_and_partial_conflict(self):
        key = self.desk.calendar[10]+"100000"
        f = self.desk.fund
        self.desk.fund = pd.concat([f.loc[:key], f.loc[key:]])
        self.assertEqual(self.open()["origin"]["reason"], "conflict")

    def test_unavailable_history(self):
        fetch = self.desk.get_market_data_ex
        def broken(*args, **kw):
            if kw["period"] == "1m" and not kw["subscribe"]:
                raise ValueError("mock")
            return fetch(*args, **kw)
        self.desk.get_market_data_ex = broken
        c = self.open()
        self.assertEqual(c["origin"]["source"], "daily")
        self.assertEqual(c["origin"]["reason"], "unavailable")
        self.finish()

    def test_late_read(self):
        fetch = self.desk.get_market_data_ex
        def late(*args, **kw):
            result = fetch(*args, **kw)
            if kw["period"] == "1m" and not kw["subscribe"]:
                self.desk.now += timedelta(minutes=25)
            return result
        self.desk.get_market_data_ex = late
        c = self.open()
        self.assertEqual(c["origin"]["source"], "daily")
        self.assertEqual(c["origin"]["reason"], "late")
        self.assertNotIn("rows", c["origin"]["minute"])
        self.finish()

    def test_no_late_retry(self):
        self.desk.pulse(6)
        self.desk.attach()
        self.desk.pulse(31)
        self.desk.pulse(33)
        c = self.desk.read()["clock"]
        self.assertEqual(c["origin"]["reason"], "not_read")
        self.assertEqual(c["origin"]["source"], "daily")
        self.assertEqual(len(self.desk.lookups), 1)

    def test_revised_daily_series(self):
        self.open()
        self.desk.state = self.finish()
        self.desk.daily_frames["510300"].iloc[14, 2] += 1
        self.desk.prepare(21)
        self.desk.pulse(6)
        self.desk.pulse(33)
        c = self.desk.read()["clock"]
        self.assertEqual(c["revision"], self.desk.today)
        self.assertFalse(c["qualified"])
        self.assertEqual(len(self.desk.lookups), 1)
        self.assertIn("历史出现修订", self.desk.html.read_text(encoding="utf8"))

    def test_realistic_recent_signal(self):
        key = self.desk.calendar[19]+"100000"
        self.desk.fund.loc[key, ["low", "close"]] = 9.5
        self.desk.daily_frames["510300"].iloc[19, 4] = 9.5
        c = self.open()
        self.assertEqual(c["origin"]["source"], "ten")
        self.assertEqual(c["before"], [0, 11])
        self.assertFalse(c["qualified"])
        self.assertEqual(c["after"], [2, 10])
        self.finish()

    def test_multiple_sets_can_merge_while_holding(self):
        c = self.q.clock_step([0, 3], list(range(12)), "jump", True)
        self.assertFalse(c["conditional"])
        self.assertEqual(c["after"], [2])
        next_day = self.q.clock_step(c["after"], c["plain_after"], "jump", False)
        self.assertFalse(next_day["conditional"])
        self.assertEqual(next_day["after"], [1])

    def test_late_return_past_decision_cannot_backfill(self):
        fetch = self.desk.get_market_data_ex
        def lost(*args, **kw):
            result = fetch(*args, **kw)
            if kw["period"] == "1m" and not kw["subscribe"]:
                self.desk.now += timedelta(minutes=30)
            return result
        self.desk.get_market_data_ex = lost
        self.desk.pulse(6)
        self.assertEqual(self.q._RUNTIME["clock_input"]["status"], "late")
        with self.assertRaisesRegex(ValueError, "错过十点计算时窗"):
            self.desk.pulse(36)
        self.assertFalse(self.desk.ledger.exists())
        self.assertEqual(len(self.desk.lookups), 1)

    def test_conflict_in_incomplete_table(self):
        f = self.desk.fund
        f.loc[self.desk.calendar[10]+"150000", "close"] = 10.01
        self.desk.fund = f.drop(self.desk.calendar[12]+"100000")
        c = self.open()
        self.assertEqual(c["origin"]["reason"], "conflict")
        self.assertEqual(c["origin"]["source"], "none")

    def test_auction_extreme_not_seen_in_minute_table(self):
        self.desk.daily_frames["510300"].iloc[14, 3] = 10.02
        c = self.open()
        self.assertEqual(c["origin"]["reason"], "conflict")
        self.assertEqual(c["before"], list(range(12)))

    def test_no_history_preload_when_a_ledger_exists(self):
        self.open()
        self.desk.state = self.finish()
        self.desk.prepare(21)
        self.desk.pulse(6)
        self.desk.pulse(33)
        c = self.desk.read()["clock"]
        self.assertEqual(len(self.desk.lookups), 1)
        self.assertEqual(c["before"], [2])
        self.assertEqual(c["after"], [1])
        self.assertFalse(c["fresh"])
        self.assertIsNone(c["revision"])
