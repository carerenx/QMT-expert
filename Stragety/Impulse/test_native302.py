# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_native302.py。V302.md。模拟时钟与数据。"""
import ast
from copy import deepcopy
from review_native302 import seed
from pathlib import Path
from tempfile import TemporaryDirectory

from check_native302 import SOURCE, Terminal
from test_timer280 import fixture
import test_native291 as original


class PartialTests(original.TestNativeCalendar):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        data = fixture()
        self.desk = Terminal(data, data.bars[:, :, 0], self.root)
        self.desk.prepare(20)
        self.q = self.desk.q

    def test_single_file(self):
        tree = ast.parse(SOURCE.read_text(encoding="utf8"), feature_version=(3, 6))
        self.assertFalse(any(isinstance(n, ast.ImportFrom) for n in ast.walk(tree)))
        imports = {v.name for n in ast.walk(tree) if isinstance(n, ast.Import) for v in n.names}
        self.assertEqual(imports, {"datetime", "json", "math", "os", "statistics", "sys", "threading"})
        calls = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        calls.update(n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute))
        self.assertFalse(calls & {"get_trade_detail_data", "passorder", "order_shares", "cancel",
                                  "ACCOUNT", "download_history_data", "subscribe_quote"})
        self.assertEqual(self.desk.ledger.parent, self.root/"Impulse302"/"PAPER")

    def recent_jump_range(self):
        day = self.desk.calendar[19]
        self.desk.fund.loc[day+"140000", "high"] = 10.30
        self.desk.daily_frames["510300"].loc[day, "high"] = 10.30
        return day

    def test_only_one_valid_day(self):
        day = self.recent_jump_range()
        self.desk.keep = [day]
        result = self.open()
        self.assertTrue(result["qualified"])
        root = result["origin"]
        self.assertEqual(root["source"], "mixed")
        self.assertEqual(root["needed"], [day])
        self.assertEqual(root["used"], [day])
        self.assertTrue(root["minute"]["rows"][-1]["ten_volume"] > 0)
        self.assertTrue(root["minute"]["rows"][-1]["grid"])
        self.assertFalse(root["minute"]["rows"][0]["grid"])
        self.desk.attach()
        self.desk.pulse(33)
        self.assertEqual(result, self.finish()["clock"])
        self.assertIn("已核十点 1 天", self.desk.html.read_text(encoding="utf8"))

    def test_missing_noncritical_minute(self):
        day = self.recent_jump_range()
        self.desk.fund = self.desk.fund.drop(self.desk.calendar[11]+"103000")
        c = self.open()
        self.assertEqual(c["origin"]["source"], "mixed")
        self.assertEqual(c["origin"]["used"], [day])
        self.assertTrue(c["qualified"])

    def test_missing_critical_minute(self):
        day = self.recent_jump_range()
        self.desk.fund = self.desk.fund.drop(day+"103000")
        c = self.open()
        self.assertFalse(c["qualified"])
        self.assertEqual(c["before"], [0, 2])
        self.assertEqual(c["origin"]["used"], [])
        self.assertFalse(c["origin"]["minute"]["rows"][-1]["grid"])
        self.assertIn(day, self.desk.html.read_text(encoding="utf8"))

    def test_zero_at_ten(self):
        day = self.recent_jump_range()
        self.desk.fund.loc[day+"100000", "volume"] = 0
        c = self.open()
        self.assertEqual(c["origin"]["minute"]["rows"][-1]["ten_volume"], 0)
        self.assertFalse(c["qualified"])
        self.assertEqual(c["origin"]["used"], [])
        self.assertEqual(c["before"], [0, 2])

    def test_mismatch_in_otherwise_complete_day(self):
        day = self.recent_jump_range()
        self.desk.daily_frames["510300"].loc[day,"high"] = 10.4
        self.desk.keep = [day]
        self.assertEqual(self.open()["before"], list(range(12)))

    def test_summary_integrity(self):
        day = self.recent_jump_range()
        self.desk.keep = [day]
        self.open()
        state = self.finish()
        self.assertEqual(seed(state), {0})
        for field, value in (("ten_volume", 0), ("count", 239), ("grid", False), ("ten", 10.7)):
            copy = deepcopy(state)
            copy["clock"]["origin"]["minute"]["rows"][-1][field] = value
            with self.assertRaises(ValueError):
                seed(copy)

    def test_calendar_integrity(self):
        day = self.recent_jump_range()
        self.desk.keep = [day]
        self.open()
        state = self.finish()
        for k, value in (("used", []), ("needed", []), ("day", "20230129"), ("source", "daily")):
            copy = deepcopy(state)
            copy["clock"]["origin"][k] = value
            with self.assertRaises(ValueError):
                seed(copy)

    def test_proof_limit(self):
        # A changed, still-positive volume is internally consistent, not externally authenticated.
        day = self.recent_jump_range()
        self.desk.keep = [day]
        self.open()
        state = self.finish()
        state["clock"]["origin"]["minute"]["rows"][-1]["ten_volume"] += 1
        self.assertEqual(seed(state), {0})
