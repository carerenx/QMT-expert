# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_timer280.py. Synthetic, offline."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import numpy as np
import pandas as pd

from check_timer280 import TimerCounter, clock, load_model


def fixture():
    codes = load_model().CODES
    days = pd.bdate_range("2026-03-02", periods=22)
    shape = (len(days), len(codes))
    bars = np.empty((len(days), 241, len(codes), 6))
    bars[:] = [10., 10.01, 9.99, 10., 500000., 5000000.]
    bars[20, 30, 0] = [10., 10.41, 9.99, 10.40, 500000., 5100000.]
    return SimpleNamespace(days=days, codes=codes, bars=bars, close=np.full(shape, 10.),
                           amount=pd.DataFrame(np.full(shape, 2e8)), reference=np.full(shape, 10.),
                           split=np.ones(shape), div=np.zeros(shape), sell_tax=np.full(len(days), .0005))


class TestTimer(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.counter = TimerCounter(fixture(), self.root)

    def prepare(self):
        self.counter.reset(20)
        self.counter.pulse(6)
        self.counter.pulse(33)
        self.assertEqual(self.counter.read_state()["mode"], "jump")

    def test_existing_late_callbacks_are_reproducible(self):
        from check_latency280 import compare
        result = compare().set_index("case")
        self.assertEqual(result.sent.tolist(), [5, 5, 5, 5, 5])
        self.assertFalse(result.at["decision", "on_time"])
        self.assertEqual(result.after_minute.tolist(), [0, 0, 5, 5, 4])
        self.assertEqual(result.flagged.tolist(), [0, 0, 5, 0, 0])

    def test_clock_labels(self):
        self.assertEqual(clock("20260330", 33, 3).strftime("%H%M%S"), "100203")
        self.assertEqual(clock("20260330", 41, 6).strftime("%H%M%S"), "101006")
        self.assertEqual(clock("20260330", 60, 3).strftime("%H%M%S"), "102903")
        self.assertEqual(clock("20260330", 99, 3).strftime("%H%M%S"), "110803")

    def test_native_bindings_and_isolation(self):
        self.prepare()
        q = self.counter.model
        for fn in (q.save, q.snapshot, q.history_at, q.pulse_timer, q.cycle, q.dispatch):
            self.assertEqual(fn.__module__, q.__name__)
        self.assertIs(q.passorder.__self__, self.counter)
        self.assertIs(q.cancel.__self__, self.counter)
        self.assertIs(q.get_trade_detail_data.__self__, self.counter)
        self.assertEqual(q.ACCOUNT, "mock")
        self.assertIn(self.root.resolve(), self.counter.ledger.resolve().parents)
        self.assertFalse(list(self.root.rglob("*.tmp")))
        self.assertEqual(load_model().MODE, "OBSERVE")

    def test_full_reload_and_next_open(self):
        first = self.counter.run_day(20)[0]
        self.assertEqual(first["orders"], 5)
        self.assertEqual(first["fills"], 5)
        self.assertEqual(first["reloads"], 1)
        self.assertEqual(first["unknown"], 5)
        second = self.counter.run_day(21)[0]
        self.assertEqual(second["orders"], 0)
        self.assertEqual(second["left"], first["left"]-1)
        self.assertEqual(second["picks"], first["picks"])
        self.assertEqual(second["cash"], first["cash"])

    def test_terminal_precedes_deals(self):
        self.prepare()
        self.counter.notify(41)
        self.counter.pulse(41)
        self.counter.restart(41)
        self.counter.notify(42)
        self.counter.pulse(42)
        state = self.counter.read_state()
        self.assertEqual(state["positions"], {})
        self.assertEqual(len(self.counter.model.outstanding(state)), 5)
        self.assertTrue(all(o["final"] == o["qty"] for o in state["orders"].values()))
        self.counter.notify(43)
        self.counter.pulse(43)
        after = self.counter.read_state()
        self.assertEqual(after["positions"], self.counter.pos)
        self.assertEqual(len(after["positions"]), 5)
        self.assertFalse(self.counter.model.outstanding(after))

    def test_new_orders_require_persisted_intent(self):
        self.prepare()
        self.counter.model.save = lambda state: None
        self.counter.notify(41)
        with self.assertRaisesRegex(ValueError, "2026-03-30T10:10"):
            self.counter.pulse(41)
        self.assertFalse(self.counter.orders)
        self.assertFalse(self.counter.router.book)

    def test_malformed_prior_day_stays_unsubmitted(self):
        self.prepare()
        state = self.counter.read_state()
        state["capital"] = 10.
        self.counter.ledger.write_text(json.dumps(state), encoding="utf8")
        self.counter.attach()
        with self.assertRaisesRegex(ValueError, "账户额度变化"):
            self.counter.pulse(41)
        self.assertFalse(self.counter.orders)

    def test_missing_bar_and_future_quote(self):
        self.prepare()
        self.counter.t = 41
        q = self.counter.model
        with self.assertRaisesRegex(ValueError, "wrong minute"):
            q.snapshot(self.counter, q.CODES[:2], self.counter.today, 40)
        original = self.counter.get_market_data_ex
        def omit(*args, **kwargs):
            result = original(*args, **kwargs)
            first = next(iter(result))
            result[first] = result[first].iloc[:0]
            return result
        self.counter.get_market_data_ex = omit
        with self.assertRaisesRegex(ValueError, "缺少指定分钟"):
            self.counter.pulse(41)
        self.assertFalse(self.counter.orders)
