# -*- coding: utf-8 -*-
# 离线测试 python -m unittest discover -s Stragety/Impulse -p "test_exit_cap243.py"。见V243.md。
from collections import defaultdict
from types import SimpleNamespace
import unittest

import numpy as np
import pandas as pd

from exit_cap_core import CODE, ExitCapRouter
from exit_review_core import first_change
from rematch_core import Router


def start(router, day="2026-01-12"):
    bar = np.array([6.74, 6.74, 6.74, 6.74, 12000., 80880.])
    m = SimpleNamespace(days=[pd.Timestamp(day)], bars=np.tile(bar, (1, 112, 2, 1)),
                        reference=np.array([[6.13, 6.13]]), sell_tax=[.0005])
    router.begin(m, 0, True, {CODE: 0, "600522": 1})
    return router


def capped(group="d12", quota=200, day="2026-01-12"):
    return start(ExitCapRouter(10, early=True, group=group, quota=quota), day)


class CapTest(unittest.TestCase):
    def test_day_total_preserves_order_and_cancel_state(self):
        events = defaultdict(list)
        r = capped()
        r.place(40, ("a", CODE, -1, 500, 6.60), "sell", events)
        for t in range(41, 51):
            r.advance(t, events)
        self.assertEqual(events[41], [("a", "cancel_requested")])
        self.assertEqual(events[51], [("a", "canceled", 200)])
        self.assertEqual([f[4] for f in r.trades], [-100, -100])
        r.place(51, ("b", CODE, -1, 300, 6.60), "sell", events)
        for t in range(52, 62):
            r.advance(t, events)
        self.assertEqual(events[62], [("b", "canceled", 0)])
        book, cash = r.close(0.)
        self.assertEqual([order[4] for order in book], [500, 300])
        self.assertAlmostEqual(cash, 200*6.74*(1-.00202)-5.)

    def test_date_code_price_and_strict_limits(self):
        for r, result in [(capped(day="2026-01-13"), 0), (capped("daily", day="2026-01-13"), 1),
                          (capped(quota=0, day="2026-01-15"), 1), (start(Router(10)), 1)]:
            r.place(40, ("a", CODE, -1, 500, 6.60), "sell", defaultdict(list))
            self.assertEqual(len(r.trades), result)
        other = capped(quota=0)
        other.place(40, ("b", "600522", -1, 500, 6.60), "sell", defaultdict(list))
        self.assertEqual(other.trades[0][4], -100)
        nonflat = capped(quota=0)
        nonflat.m.bars[0, 40, 0, 1] = 6.75
        nonflat.place(40, ("c", CODE, -1, 500, 6.60), "sell", defaultdict(list))
        self.assertEqual(nonflat.trades[0][4], -100)
        strict = capped()
        strict.place(40, ("d", CODE, -1, 500, 6.60), "strict", defaultdict(list))
        self.assertEqual(strict.trades, [])

    def test_reject_bad_caps_and_overfill(self):
        for q in (-100, 100., True, 50, 2900):
            with self.assertRaises(ValueError):
                capped(quota=q)
        with self.assertRaises(ValueError):
            capped(group="extra")
        for n in (-100, 600, 150):
            r = start(Router(10))
            r.available = lambda *args: n
            with self.assertRaises(ValueError):
                r.place(40, ("a", CODE, -1, 500, 6.60), "sell", defaultdict(list))

    def test_first_change_handles_identical_prefix(self):
        x = ("2026-07-09", 43, "000960", 1, 100, 35.55)
        y = ("2026-07-09", 43, "000960", 1, 200, 35.55)
        z = ("2026-07-27", 40, "000725", -1, 1300, 5.78)
        self.assertEqual(first_change([x, z], [z]), (x, None))
        self.assertEqual(first_change([z], [x, z]), (None, x))
        self.assertEqual(first_change([x], [y]), (x, y))
        self.assertEqual(first_change([x], [x]), (None, None))
        with self.assertRaises(AssertionError):
            first_change([x, x], [x])
