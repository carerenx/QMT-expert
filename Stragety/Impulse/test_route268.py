# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_route268.py. Fakes only. See V268.md."""
import datetime
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import Mock, patch
import unittest

from check_qmt253 import strategy
from test_book267 import tick
from test_qmt253 import Feed


class TestRecord(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = patch("os.path.expanduser", return_value=self.tmp.name)
        root.start()
        self.addCleanup(root.stop)
        self.q = strategy()
        self.q._log = Mock()
        self.q.MODE = "LIVE"
        self.q.ACCOUNT = "mock"
        self.q.LIVE_CAPITAL = 50000.
        self.c = Feed()
        self.clock = datetime.datetime(2026, 12, 29, 10, 10, 3)
        self.q.observed_at = lambda: self.clock
        self.q.get_trade_detail_data = lambda a, k, name: [SimpleNamespace(m_dAvailable=50000.)] if name == "ACCOUNT" else []
        self.q.passorder = Mock()
        self.q.cancel = Mock(side_effect=AssertionError("unexpected cancel"))
        self.q.cycle(self.c, self.clock.replace(minute=2))
        self.c.get_full_tick = Mock(side_effect=lambda names: {n: tick() for n in names})

    def read(self):
        return self.q.load_last(self.c.day)

    def run_batch(self):
        self.q.cycle(self.c, self.clock)
        self.c.get_full_tick.assert_called_once()
        self.assertEqual(self.q.passorder.call_count, 5)
        self.assertFalse(self.read()["halt"])
        return [row["price_check"] for row in self.read()["orders"].values()]

    def test_pre_submit_identity(self):
        def check(*args):
            key = args[-2]
            state = self.read()
            order = state["orders"][key]
            self.assertEqual(order["filled"], 0)
            self.assertEqual(order["price_check"]["limit"], int(round(args[5]*100)))
            self.assertEqual(order["price_check"]["source"], "ask")
            self.assertEqual(state["evidence"]["41"]["quote_label"], "20261229100900")

        self.q.passorder.side_effect = check
        rows = self.run_batch()
        self.assertTrue(all(r["status"] == "ok" for r in rows))
        self.assertFalse(list(Path(self.tmp.name).rglob("*.tmp")))

    def test_mixed_fresh_stale_and_missing(self):
        def mixed(names):
            data = {n: tick() for n in names}
            data[names[0]] = dict(lastClose=10.)
            data[names[1]] = tick(minute=9)
            data[names[2]] = tick(9.8, 9.79)
            return data

        self.c.get_full_tick.side_effect = mixed
        rows = self.run_batch()
        self.assertEqual([r["status"] for r in rows], ["unknown", "time", "ok", "ok", "ok"])
        self.assertLess(rows[2]["margin"], 0)
        self.assertNotIn("margin", rows[0])
        self.assertNotIn("margin", rows[1])

    def test_cross_minute_has_no_valid_book(self):
        self.q.observed_at = Mock(side_effect=[self.clock, self.clock + datetime.timedelta(minutes=1)])
        self.assertEqual(self.run_batch(), [dict(status="late")]*5)
        ev = self.read()["evidence"]["41"]
        self.assertNotEqual(ev["quote_start"], ev["quote_end"])

    def test_failure_records_only_attempted_key(self):
        self.q.passorder.side_effect = RuntimeError("unknown submission")
        with self.assertRaisesRegex(RuntimeError, "unknown submission"):
            self.q.cycle(self.c, self.clock)
        first = self.read()
        self.assertEqual(len(first["orders"]), 1)
        self.assertTrue(first["halt"])
        self.assertEqual(next(iter(first["orders"].values()))["price_check"]["status"], "ok")
        self.q.init(self.c)
        self.q.cycle(self.c, self.clock.replace(minute=11))
        self.q.passorder.assert_called_once()
        self.assertEqual(first["orders"], self.read()["orders"])

    def test_wrong_reference_or_limit(self):
        order = dict(side=1, code="000001", limit=10.5)
        quotes = {"000001": dict(ref=10., close=10., volume=20000)}
        self.q.note_prices([order], {"000001.SZ": tick()}, quotes, self.c.day, 41, self.clock, self.clock)
        self.assertEqual(order["price_check"]["status"], "unknown")
        self.assertIn("限价", order["price_check"]["error"])
        self.q.passorder.assert_not_called()
