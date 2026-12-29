# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_rotation269.py. No accounts. See V269.md."""
from copy import deepcopy
import datetime
from pathlib import Path
import tempfile
from unittest.mock import Mock, patch
import unittest

from check_qmt253 import strategy
from test_qmt253 import Feed
from test_book267 import tick


class TestRotation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = patch("os.path.expanduser", return_value=self.tmp.name)
        root.start()
        self.addCleanup(root.stop)
        self.q = strategy()
        self.q._log = Mock()
        self.c = Feed()
        self.q.get_trade_detail_data = Mock(side_effect=AssertionError("account"))
        self.q.passorder = Mock(side_effect=AssertionError("order"))
        self.q.cancel = Mock(side_effect=AssertionError("cancel"))

    def tearDown(self):
        for fn in (self.q.get_trade_detail_data, self.q.passorder, self.q.cancel):
            fn.assert_not_called()

    def cycle(self, minute):
        t = datetime.datetime(2026, 12, 29, 10, minute, 3)
        self.q.observed_at = lambda: t
        self.c.get_full_tick = lambda names: {name: tick(minute=minute) for name in names}
        self.q.cycle(self.c, t)
        return self.q.load_last(self.c.day)

    def rotate(self):
        self.q.save(dict(day=self.c.dates[-2], run="OBSERVE", left=0, orders={}, positions={}, halt="",
                         targets=["000001", "600050", "601138"]))
        self.cycle(2)
        self.cycle(9)
        self.cycle(10)
        first = self.cycle(11)
        self.assertTrue(self.q.needs_rotation(first))
        self.assertNotIn("done", self.q._RUNTIME)
        return first

    def test_once_with_restarts(self):
        first = self.rotate()
        n = len(self.c.reads)
        self.q.init(self.c)
        self.cycle(28)
        self.assertEqual(len(self.c.reads), n)
        last = self.cycle(29)
        self.assertEqual(self.c.reads[-1], ("1m", "20261229102800", "20261229102800", 5))
        self.assertEqual(last["rotation_read"]["status"], "ok")
        self.assertEqual(last["rotation_read"]["codes"], first["targets"])
        self.assertTrue(all(first[k] == last[k] for k in first))
        self.assertEqual(self.q._RUNTIME["done"], self.c.day)
        self.q.init(self.c)
        self.assertEqual(self.cycle(29), last)
        self.assertEqual(len(self.c.reads), n+1)
        text = (Path(self.tmp.name)/"Impulse253/OBSERVE/20261229_result.html").read_text(encoding="utf8")
        self.assertIn("10:29 换仓候选", text)

    def test_without_old_exits_finishes_normally(self):
        self.cycle(2)
        self.cycle(10)
        self.cycle(11)
        self.assertEqual(self.q._RUNTIME["done"], self.c.day)
        self.assertNotIn("rotation_read", self.cycle(29))
        self.assertFalse(self.q.needs_rotation(dict(exit_watch=["000001"], targets=[])))
        self.assertFalse(self.q.needs_rotation(dict(exit_watch=[], targets=["600050"])))

    def test_missed_is_not_reconstructed(self):
        self.rotate()
        n = len(self.c.reads)
        self.assertNotIn("rotation_read", self.cycle(30))
        self.assertEqual(n, len(self.c.reads))

    def test_cross_minute(self):
        state = self.rotate()
        start = datetime.datetime(2026, 12, 29, 10, 29, 59)
        self.q.observed_at = Mock(side_effect=[start, start+datetime.timedelta(seconds=1)])
        self.q.observe_rotation(self.c, state)
        self.assertEqual(state["rotation_read"]["status"], "late")
        self.assertNotIn("terms", state["rotation_read"])

    def test_missing_first_and_wrong_reference(self):
        state = self.rotate()
        state["reads"].pop("1010")
        self.q.save(state)
        self.assertTrue(all("before" not in v for v in self.cycle(29)["rotation_read"]["terms"].values()))
        self.q.init(self.c)
        state["refs"][state["targets"][0]] = 9.99
        self.q.save(state)
        result = self.cycle(29)
        self.assertIn("参考价变化", self.q.rotation_panel(result))

    def test_failed_read_no_retry(self):
        before = self.rotate()
        self.c.stale = True
        failed = self.cycle(29)
        self.assertEqual(failed["rotation_read"]["status"], "failed")
        self.assertEqual(failed["preview"], before["preview"])
        self.c.stale = False
        self.q.init(self.c)
        self.assertEqual(failed, self.cycle(29))

    def test_same_limit_different_capacity(self):
        first = dict(close=20.99, ref=21., volume=40000)
        other = dict(first, volume=60000)
        self.assertEqual(self.q.rotation_terms(first)["limit"], 2119)
        self.assertEqual(self.q.rotation_terms(first)["lots"], 4)
        self.assertEqual(self.q.rotation_terms(other)["lots"], 6)
        state = deepcopy(self.rotate())
        self.q.MODE = "LIVE"
        with self.assertRaisesRegex(ValueError, "仅观察"):
            self.q.observe_rotation(self.c, state)
