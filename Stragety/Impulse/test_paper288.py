# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_paper288.py. Synthetic inputs, scratch home."""
import ast
from datetime import timedelta
import inspect
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from check_disk288 import Disk
from check_paper288 import Market, model
from test_timer280 import fixture


class TestPaper(TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.data = fixture()
        self.disk = Disk(self.data, self.tmp)
        self.disk.prepare(20)
        self.disk.pulse(6)
        self.disk.pulse(33)

    def opening(self):
        for t in (40, 41):
            self.disk.pulse(t)
        return self.disk.read()

    def test_storage_and_no_trading_methods(self):
        q = self.disk.q
        tree = ast.parse(inspect.getsource(q), feature_version=(3, 6))
        imports = [n.name for node in ast.walk(tree) if isinstance(node, ast.Import) for n in node.names]
        self.assertFalse(any(isinstance(node, ast.ImportFrom) for node in ast.walk(tree)))
        self.assertLessEqual(set(imports), {"datetime", "json", "math", "os", "statistics", "sys", "threading"})
        calls = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        calls.update(n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute))
        self.assertFalse({"get_trade_detail_data", "passorder", "order_shares", "cancel", "ACCOUNT"} & calls)
        self.assertEqual(self.disk.ledger.parent, self.tmp/"Impulse288"/"PAPER")
        self.assertIn("无账户连接", self.disk.html.read_text(encoding="utf8"))

    def test_html_without_external_dependencies(self):
        q = self.disk.q
        state = self.disk.read()
        state["halt"] = "<tag>&'test\""
        text = q.paper_page(state)
        self.assertNotIn("<tag>", text)
        self.assertIn("&lt;tag&gt;&amp;&#x27;test&quot;", text)
        self.assertNotIn("<script", text)
        self.assertNotIn("http", text)

    def test_observe_completed_bar_once_across_reload(self):
        state = self.opening()
        self.assertEqual(len(state["orders"]), 5)
        self.assertFalse(state["positions"])
        self.disk.attach()
        self.disk.pulse(41)
        self.assertEqual(state, self.disk.read())
        self.disk.pulse(42)
        self.assertFalse(self.disk.read()["positions"])
        self.disk.pulse(43)
        closed = self.disk.read()
        self.assertEqual(len(closed["positions"]), 5)
        self.assertTrue(closed["done"])
        self.assertEqual(closed["free"], {})
        self.assertEqual(len(closed["evidence"]["43"]["examined"]), 5)
        self.assertTrue(all(o["closed"] == 43 for o in closed["orders"].values()))
        self.disk.attach()
        self.disk.pulse(43)
        self.assertEqual(closed, self.disk.read())

    def test_remainder_after_partial_fill_and_no_double_fee(self):
        self.data.bars[20, 41, :, 4:] = [10000., 100000.]
        self.opening()
        self.disk.pulse(42)
        self.disk.pulse(43)
        state = self.disk.read()
        self.assertTrue(all(o["cancel"] and o["filled"] == 100 and o["final"] is None
                            for o in state["orders"].values()))
        self.disk.attach()
        self.disk.pulse(44)
        for o in self.disk.read()["orders"].values():
            self.assertEqual(o["final"], 900)
            self.assertEqual(len(o["deals"]), 2)
            self.assertAlmostEqual(o["fees"], 5+900*10.01*.00152)

    def test_zero_execution_retry_only_at_plus_twelve(self):
        self.data.bars[20, 41:52, :, 1:4] = [10.2, 10.2, 10.2]
        self.data.bars[20, 41:52, :, 5] = 5100000.
        self.opening()
        for t in range(42, 53):
            self.disk.pulse(t)
        before = self.disk.read()
        self.assertEqual(len(before["orders"]), 5)
        self.assertTrue(all(o["final"] is None for o in before["orders"].values()))
        self.disk.pulse(53)
        state = self.disk.read()
        self.assertEqual(len(state["orders"]), 10)
        self.assertTrue(all(o["final"] == 0 and o["closed"] == 53
                            for o in state["orders"].values() if o["start"] == 41))
        self.assertEqual(len(state["evidence"]["52"]["books"]), 5)
        self.assertFalse(state["evidence"]["52"]["issued"])

    def test_fill_on_last_allowed_bar(self):
        self.data.bars[20, 41:51, :, 4:] = 0.
        self.opening()
        for t in range(42, 54):
            self.disk.pulse(t)
        state = self.disk.read()
        self.assertTrue(all(o["closed"] == 53 and list(o["deals"]) == ["51"]
                            for o in state["orders"].values()))
        self.assertEqual(len(state["orders"]), 5)

    def test_absent_bar_no_fill_or_reconstruction(self):
        self.opening()
        self.disk.pulse(42)
        self.disk.pulse(44)
        state = self.disk.read()
        self.assertIn("漏读", state["halt"])
        self.assertEqual(state["missed"], [[43, 43]])
        self.assertEqual(state["cash"], 50000.)
        self.assertFalse(state["positions"])
        self.assertIn("记录有缺口", self.disk.html.read_text(encoding="utf8"))

    def test_no_creation_after_quote_crosses(self):
        d = self.disk
        d.pulse(40)
        q = d.q
        normal = d.get_full_tick
        def delay(symbols):
            tick = normal(symbols)
            d.now += timedelta(minutes=1)
            return tick
        d.get_full_tick = delay
        with self.assertRaisesRegex(ValueError, "取价跨分钟"):
            d.pulse(41)
        self.assertFalse(d.read()["orders"])
        d.get_full_tick = normal
        d.pulse(42)
        state = d.read()
        self.assertIsNone(state["budget"])
        self.assertTrue(state["done"])
        self.assertEqual(state["missed"], [[41, 41]])

    def test_first_decision_passed(self):
        d = Disk(self.data, self.tmp/"Impulse288")
        d.prepare(20)
        d.pulse(6)
        with self.assertRaisesRegex(ValueError, "错过十点"):
            d.pulse(36)
        self.assertFalse(d.ledger.exists())

    def test_corporate_action_and_credit(self):
        q = model()
        old = dict(cash=1000., positions={"600570": 200}, due={}, locks={})
        history = {"600570": [(13., 13., 0.)]}
        quotes = {"600570": {"ref": 10.}}
        with self.assertRaisesRegex(ValueError, "参考价变化"):
            q.carry(old, "20220818", history, quotes)
        q.ACTIONS["20220818", "600570"] = (200, 10., 60, "20220819", 40., "20220819")
        first = q.carry(old, "20220818", history, quotes)
        self.assertEqual((first["positions"]["600570"], first["free"]["600570"], first["cash"]), (260, 200, 1000.))
        second = q.carry(first, "20220819", {"600570": [(10., 10., 0.)]}, quotes)
        self.assertEqual(second["free"]["600570"], 260)
        self.assertEqual(second["cash"], 1040.)
        self.assertFalse(second["due"])
        self.assertEqual(old["positions"]["600570"], 200)

    def test_unknown_book_same_simulation(self):
        old = Market(self.data, model()).session(20)
        self.opening()
        self.disk.pulse(42)
        self.disk.pulse(43)
        new = self.disk.read()
        self.assertEqual((new["positions"], new["cash"]), (old["positions"], old["cash"]))
        self.assertTrue(all(o["price_check"]["status"] == "unknown" for o in old["orders"].values()))
        self.assertTrue(all(o["depth_check"]["qty"] == o["qty"] for o in new["orders"].values()))

    def test_pending_prevents_new_day(self):
        self.opening()
        self.disk.attach()
        self.disk.prepare(21)
        self.disk.pulse(6)
        with self.assertRaisesRegex(ValueError, "上日模拟未结束"):
            self.disk.pulse(33)
        self.assertFalse(self.disk.ledger.exists())
