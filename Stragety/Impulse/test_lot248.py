# -*- coding: utf-8 -*-
# 离线测试 python -m unittest discover -s Stragety/Impulse -p "test_lot248.py"。见V248.md。
from collections import defaultdict
from types import SimpleNamespace
import unittest

import numpy as np
import pandas as pd

from buy_cap_core import CODE, PurchaseCap


class PurchaseLimitTest(unittest.TestCase):
    def order(self, cap, day, submitted=300, side=1, code=CODE, price=10.):
        bar = np.array([10., 10., 10., 10., 200000., 2000000.])
        m = SimpleNamespace(days=[pd.Timestamp(day)], bars=np.tile(bar, (1, 110, 1, 1)),
                            reference=np.array([[10.]]), sell_tax=np.array([.0005]))
        router = cap(cap.rest, early=True)
        router.begin(m, 0, True, {code: 0})
        events = defaultdict(list)
        router.place(41, ("req", code, side, submitted, price), "strict", events)
        for t in range(42, 42+cap.rest):
            router.advance(t, events)
        orders = router.close(50000.)[0]
        self.assertEqual(orders[0][4], submitted)
        return orders[0][6]

    def test_day_limit_expires_after_reissue(self):
        cap = PurchaseCap("day", 0)
        self.assertEqual(self.order(cap, "2026-06-09"), 300)
        self.assertEqual(self.order(cap, "2026-06-10"), 200)
        self.assertEqual(self.order(cap, "2026-06-10", 100), 0)
        self.assertEqual(self.order(cap, "2026-06-11", 100), 100)
        self.assertEqual(cap.used, 200)

    def test_no_consumption_for_rejected_price_or_other_security(self):
        cap = PurchaseCap("episode", 0)
        self.assertEqual(self.order(cap, "2026-06-09", price=9.), 0)
        self.assertEqual(self.order(cap, "2026-06-09", code="000725"), 300)
        self.assertEqual(self.order(cap, "2026-06-10", 100), 100)
        self.assertEqual(self.order(cap, "2026-06-11"), 100)
        self.assertEqual(self.order(cap, "2026-06-25"), 0)
        self.assertEqual(self.order(cap, "2026-06-26"), 300)

    def test_remainder_never_resets_or_affects_sales(self):
        cap = PurchaseCap("episode", 10)
        self.assertEqual(self.order(cap, "2026-06-09"), 100)
        self.assertEqual(self.order(cap, "2026-06-10"), 0)
        self.assertEqual(self.order(cap, "2026-06-10", 100, -1), -100)
        self.assertEqual(cap.used, 100)
        self.assertEqual(self.order(PurchaseCap("control", 10), "2026-06-09"), 300)
        with self.assertRaises(ValueError):
            PurchaseCap("episode", 3)


if __name__ == "__main__":
    unittest.main()
