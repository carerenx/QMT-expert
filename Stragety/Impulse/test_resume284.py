# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_resume284.py. All accounts are simulated."""
from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from check_resume284 import NativeTimer, model
from check_timer280 import clock, filesystem
from test_qmt253 import Feed
from test_timer280 import fixture


class NativeResume(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.c = NativeTimer(fixture(), self.root)
        self.c.reset(20)
        self.c.pulse(6)
        self.c.pulse(33)

    def pulse(self, minute, second=3):
        self.c.notify(minute)
        self.c.pulse(minute, second)

    def cut(self, minute, count=1, after_save=False):
        c = self.c
        q = c.model
        start = len(c.orders)
        original = q.os.replace
        def delay(*args):
            c.submit(*args)
            if len(c.orders) == start + count:
                c.now += timedelta(seconds=1)
        def cross_on_write(src, dst):
            original(src, dst)
            if len(c.read_state()["orders"]) == start + count + 1:
                c.now += timedelta(seconds=1)
        if after_save:
            q.os.replace = cross_on_write
        else:
            q.passorder = delay
        try:
            self.pulse(minute, 59)
        finally:
            q.os.replace = original
            q.passorder = c.submit
        self.assertEqual(len(c.orders), start + count)
        c.attach()
        return c.read_state()["window_misses"][-1]

    def confirm(self, miss):
        state = self.c.read_state()
        self.assertEqual(len(state["positions"]), 5)
        self.assertEqual(state["positions"], self.c.pos)
        self.assertFalse(self.c.model.outstanding(state))
        marked = [o for o in state["orders"].values() if "replaces_unsent" in o]
        self.assertCountEqual([o["code"] for o in marked], miss["unsent"])
        for o in marked:
            key = o["replaces_unsent"]
            self.assertEqual(miss["eligible"][o["code"]]["key"], key)
            self.assertNotIn(key, state["orders"])
            self.assertNotIn(key, self.c.orders)
        return marked

    def test_reload_on_both_sides_of_first_reprice(self):
        miss = self.cut(41)
        self.assertEqual(miss["step"], "before_save")
        self.pulse(42)
        self.assertEqual(len(self.c.orders), 1)
        self.pulse(43)
        self.assertEqual(len(self.c.orders), 5)
        self.c.attach()
        self.c.pulse(43, 15)
        self.pulse(44)
        self.pulse(45)
        self.assertEqual(len(self.c.orders), 5)
        marked = self.confirm(miss)
        self.assertEqual([o["start"] for o in marked], [43]*4)

    def test_after_save_updates_price_volume_and_origin_once(self):
        miss = self.cut(41, 2, True)
        self.assertEqual(miss["step"], "after_save")
        code = miss["unsent"][0]
        self.c.m.bars[20, 41, self.c.indices[code]] = [10.2, 10.21, 10.19, 10.2, 40000., 408000.]
        for t in range(42, 48):
            self.pulse(t)
        marked = self.confirm(miss)
        changed = next(o for o in marked if o["code"] == code)
        self.assertEqual((changed["qty"], changed["limit"]), (400, 10.3))
        self.assertEqual(self.c.pos[code], 900)
        self.assertEqual(len(self.c.orders), 6)

    def test_repeated_crossings(self):
        miss = self.cut(41)
        for t in (43, 45, 47):
            self.pulse(t-1)
            followup = self.cut(t, 1, t == 45)
            self.assertNotIn("eligible", followup)
        for t in range(48, 52):
            self.pulse(t)
        marked = self.confirm(miss)
        self.assertEqual(sorted(o["start"] for o in marked), [43, 45, 47, 49])
        self.assertEqual(len(self.c.orders), 5)

    def test_wait_for_sibling_even_after_cancel(self):
        self.c.m.bars[20, 41, :, 4:] = 0.
        miss = self.cut(41)
        for t in (42, 43):
            self.pulse(t)
            self.assertEqual(len(self.c.orders), 1)
        self.c.attach()
        for t in (44, 45, 46):
            self.pulse(t)
        self.assertEqual(len(self.c.cancels), 1)
        self.assertEqual([o["start"] for o in self.confirm(miss)], [44]*4)

    def test_zero_entered_clears_budget(self):
        miss = self.cut(41, 0, True)
        self.assertNotIn("eligible", miss)
        for t in range(42, 62):
            self.pulse(t)
        self.assertIsNone(self.c.read_state()["budget"])
        self.assertFalse(self.c.orders)

    def test_new_bars_unusable_until_window_end(self):
        miss = self.cut(41)
        self.c.m.bars[20, 41:59, :, 4:] = 0.
        for t in range(42, 65):
            self.pulse(t)
        self.assertEqual(len(self.c.orders), 1)
        self.assertFalse(set(miss["unsent"]) & set(self.c.pos))
        self.assertFalse(self.c.model.outstanding(self.c.read_state()))

    def test_failure_after_call_has_no_retry(self):
        def uncertain(*args):
            self.c.submit(*args)
            raise RuntimeError("模拟返回异常")
        self.c.model.passorder = uncertain
        with self.assertRaisesRegex(ValueError, "模拟返回异常"):
            self.pulse(41)
        self.c.attach()
        for t in (42, 43, 44):
            self.pulse(t)
        saved = json.loads(self.c.ledger.read_bytes())
        self.assertIn("模拟返回异常", saved["halt"])
        self.assertFalse(saved.get("window_misses"))
        self.assertEqual(len(self.c.orders), 1)
        self.assertEqual(saved["positions"], self.c.pos)

    def test_unresolved_order_times_out_without_replacement(self):
        self.cut(41)
        self.c.events.clear()
        for row in self.c.orders.values():
            row.m_strOrderSysID = ""
        for t in range(42, 55):
            self.pulse(t)
        saved = json.loads(self.c.ledger.read_bytes())
        self.assertEqual(len(self.c.orders), 1)
        self.assertIn("回报超时", saved["halt"])
        self.assertEqual(len(self.c.model.outstanding(saved)), 1)

    def test_missed_sale_does_not_mask_later_rotation_buy(self):
        c = self.c
        state = c.read_state()
        code = c.model.STOCKS[-1]
        c.pos[code] = 100
        c.free[code] = 100
        state.update(opening={code: 100}, positions={code: 100})
        state["refs"][code] = 10.
        c.model.save(state)
        sale = self.cut(40, 0, True)
        self.assertNotIn("eligible", sale)
        for t in range(41, 60):
            self.pulse(t)
        self.assertFalse(c.pos)
        self.assertEqual(len(c.orders), 1)
        miss = self.cut(60)
        for t in range(61, 65):
            self.pulse(t)
        self.assertEqual(len(c.orders), 6)
        self.assertEqual([o["start"] for o in self.confirm(miss)], [62]*4)

    def test_synthetic_repeated_runner(self):
        from check_repeated284 import Repeated
        trial = Repeated(fixture()).step(20, None, 1)
        self.assertEqual(trial["crossings"], 4)
        self.assertEqual([o["start"] for o in trial["details"]], [41, 43, 45, 47, 49])
        self.assertEqual([len(o["skipped"].split()) for o in trial["details"]], [4, 3, 2, 1, 0])
        self.assertEqual(len(trial["pos"]), 5)

    def test_no_trading_in_original_file(self):
        q = model()
        q.os = filesystem(self.root)
        q._log = Mock()
        q.passorder = Mock(side_effect=AssertionError("unexpected call"))
        q.get_trade_detail_data = Mock(side_effect=AssertionError("unexpected query"))
        q.cancel = Mock(side_effect=AssertionError("unexpected cancel"))
        feed = Feed()
        q.init(feed)
        for t in (6, 33, 41, 42):
            at = clock(feed.day, t, 3)
            q.observed_at = lambda: at
            q.cycle(feed, at)
        state = q.load_last(feed.day)
        self.assertEqual(state["run"], "OBSERVE")
        self.assertEqual(len(state["preview"]["orders"]), 5)
        self.assertFalse(state["orders"])
        self.assertTrue((self.root/"Impulse284"/"OBSERVE"/(feed.day+".json")).exists())
        self.assertFalse((self.root/"Impulse281").exists())
        for callback in (q.passorder, q.get_trade_detail_data, q.cancel):
            callback.assert_not_called()
