# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_window281.py. No external process."""
from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from check_latency280 import compare
from check_timer280 import clock, filesystem
from check_window281 import WindowCounter, model
from test_qmt253 import Feed
from test_timer280 import fixture


class TestWindow281(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def start(self):
        counter = WindowCounter(fixture(), self.root)
        counter.reset(20)
        counter.pulse(6)
        counter.pulse(33)
        return counter

    def test_fixed_late_cases(self):
        result = compare(WindowCounter)
        self.assertEqual(result.sent.tolist(), [5, 0, 0, 0, 1])
        self.assertEqual(result.recorded.tolist(), result.sent.tolist())
        self.assertEqual(result.after_minute.sum(), 0)
        self.assertIn("未开新计划", result.error.iloc[1])
        self.assertEqual(result.error.tolist().count(""), 4)

    def test_return_crosses_poll_original_and_never_send_rest(self):
        counter = self.start()
        first = counter.submit
        def cross(*args):
            first(*args)
            counter.now += timedelta(seconds=1)
        counter.model.passorder = cross
        counter.notify(41)
        counter.pulse(41, 59)
        record = counter.read_state()
        self.assertEqual(len(counter.orders), 1)
        skip = record["window_misses"][0]
        self.assertEqual(skip["entered"], list(counter.orders))
        self.assertEqual(skip["step"], "before_save")
        self.assertEqual(set(skip["unsent"]), set(record["exhausted"]))
        self.assertEqual(len(skip["unsent"]), 4)
        counter.attach()
        for t in (42, 43, 44, 60):
            counter.notify(t)
            counter.pulse(t)
        final = counter.read_state()
        self.assertEqual(len(counter.orders), 1)
        self.assertEqual(len(final["positions"]), 1)
        self.assertEqual(final["positions"], counter.pos)
        self.assertFalse(counter.model.outstanding(final))

    def test_no_budget_recreated_after_write_crosses(self):
        counter = self.start()
        q = counter.model
        original = q.os.replace
        def delay(src, dst):
            original(src, dst)
            if counter.read_state()["orders"]:
                counter.now += timedelta(seconds=1)
        q.os.replace = delay
        counter.notify(41)
        counter.pulse(41, 59)
        self.assertIsNone(counter.read_state()["budget"])
        self.assertEqual(counter.read_state()["window_misses"][0]["step"], "after_save")
        counter.attach()
        for t in (42, 43, 60):
            counter.notify(t)
            counter.pulse(t)
        self.assertFalse(counter.orders)
        self.assertFalse(counter.read_state()["orders"])
        self.assertFalse(counter.model.outstanding(counter.read_state()))

    def test_uncertain_call_stays_in_ledger(self):
        counter = self.start()
        q = counter.model
        def uncertain(*args):
            counter.submit(*args)
            raise RuntimeError("模拟返回异常")
        q.passorder = uncertain
        counter.notify(41)
        with self.assertRaisesRegex(ValueError, "模拟返回异常"):
            counter.pulse(41)
        saved = json.loads(counter.ledger.read_bytes())
        self.assertEqual(len(saved["orders"]), 1)
        self.assertEqual(list(q.outstanding(saved)), list(counter.orders))
        self.assertIn("模拟返回异常", saved["halt"])
        counter.attach()
        counter.notify(42)
        counter.pulse(42)
        counter.notify(43)
        counter.pulse(43)
        state = json.loads(counter.ledger.read_bytes())
        self.assertEqual(len(counter.orders), 1)
        self.assertEqual(state["positions"], counter.pos)
        self.assertFalse(counter.model.outstanding(state))

    def test_late_sale_gets_fresh_quote_next_minute(self):
        counter = self.start()
        q = counter.model
        code = q.STOCKS[0]
        counter.pos[code] = 100
        counter.free[code] = 100
        state = counter.read_state()
        state.update(mode="cash", targets=[], opening={code: 100}, positions={code: 100},
                     refs={code: 10.}, exposure=1., left=0)
        q.save(state)
        original = counter.get_full_tick
        def delay(symbols):
            counter.now += timedelta(seconds=1)
            return original(symbols)
        counter.get_full_tick = delay
        counter.notify(40)
        counter.pulse(40, 59)
        self.assertFalse(counter.orders)
        counter.get_full_tick = original
        counter.notify(41)
        counter.pulse(41)
        state = counter.read_state()
        self.assertEqual(len(counter.orders), 1)
        row = next(iter(state["orders"].values()))
        self.assertEqual((row["start"], row["side"]), (41, -1))
        self.assertEqual(state["evidence"]["41"]["quote_label"], counter.today+"100900")

    def test_partial_batch_remainder_can_cancel_and_receive_late_trade(self):
        counter = self.start()
        counter.m.bars[20, 41, :, 4:] = 0.
        submit = counter.submit
        def delay(*args):
            submit(*args)
            counter.now += timedelta(seconds=1)
        counter.model.passorder = delay
        counter.notify(41)
        counter.pulse(41, 59)
        counter.attach()
        for t in (42, 43, 44, 45):
            counter.notify(t)
            counter.pulse(t)
        final = counter.read_state()
        self.assertEqual(len(counter.cancels), 1)
        self.assertEqual(len(counter.orders), 1)
        self.assertFalse(counter.model.outstanding(final))
        self.assertEqual(len(final["positions"]), 1)
        self.assertEqual(final["positions"], counter.pos)

    def test_observe_new_ledger_and_no_account(self):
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
        record = q.load_last(feed.day)
        self.assertEqual(record["run"], "OBSERVE")
        self.assertEqual(record["reads"]["1010"]["status"], "ok")
        self.assertEqual(record["reads"]["1011"]["status"], "ok")
        self.assertEqual(len(record["preview"]["orders"]), 5)
        self.assertFalse(record["orders"])
        self.assertTrue((self.root/"Impulse281"/"OBSERVE"/(feed.day+".json")).exists())
        self.assertFalse((self.root/"Impulse253").exists())
        for callback in (q.passorder, q.get_trade_detail_data, q.cancel):
            callback.assert_not_called()

    def test_date_and_minute_edges(self):
        q = model()
        for minute in (40, 41, 60, 99):
            end = clock("20260330", minute, 59).replace(microsecond=999999)
            self.assertTrue(q.same_window("20260330", minute, end))
            self.assertFalse(q.same_window("20260330", minute, end+timedelta(microseconds=1)))
            self.assertFalse(q.same_window("20260331", minute, end))
