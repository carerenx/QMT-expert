# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_bounds334.py
# V334.md。离线检查买卖窗、实际成交与边界、资金分配的宽松上限。
import unittest

import numpy as np

from bounds334 import aggregate, calculate, favorable, upper_stock
from stress_round314 import PLAN
from ranges334 import window


class Bounds(unittest.TestCase):
    def test_cover(self):
        bars = np.ones((115, 6))
        bars[:, 1] = np.arange(115)+1
        bars[:, 2] = np.arange(115)+1
        q = aggregate(bars)
        self.assertEqual(window(q, 1), (42., 71.))
        self.assertEqual(window(q, -1), (37., 111.))

    def test_empty_minute(self):
        bars = np.ones((115, 6))
        bars[41, 1] = 70
        bars[41, 4] = 0
        self.assertEqual(window(aggregate(bars), 1), (1., 1.))

    def test_cash(self):
        self.assertEqual(favorable(30000, {"a": (7501, 7503)}), (None, ""))
        value = favorable(50000, {"a": (3000, 3100), "b": (600, 510)})
        self.assertEqual(value, (310, "a=400 b=100"))

    def test_flat(self):
        self.assertEqual(favorable(20000, {"a": (5000, 5000)}), (0, "a=100"))

    def test_slot_cap_and_fees(self):
        self.assertEqual(upper_stock(2262, 2260, 2273, 30000, PLAN[0]), (600000, -53320, 200))
        self.assertEqual(upper_stock(2262, 2260, 2273, 50000, PLAN[0]), (1000000, 9893360, 400))
        self.assertEqual(upper_stock(2262, 2260, 2273, 50000, PLAN[-1]), (1000000, -18238640, 400))
        self.assertEqual(upper_stock(9100, 8500, 8050, 30000, PLAN[0]), (750000, None, 0))

    def test_fixed(self):
        data = {("a", "x"): {k: (1, 12, 10, 11, 1) for k in range(40, 111, 5)},
                ("b", "x"): {k: (1, 9, 8, 8, 1) for k in range(40, 111, 5)}}
        orders = [dict(code="x", day="a", side=1, qty=100, price=11, fee=5),
                  dict(code="x", day="b", side=-1, qty=100, price=9, fee=6)]
        r = calculate(data, orders, "a", "b", 30000, "base", "1m_qty")
        self.assertEqual([r[k] for k in ("worst", "best", "gross", "net", "outside")], [-400, -100, -200, -211, 0])
        with self.assertRaises(AssertionError):
            calculate(data, orders[:1], "a", "b", 30000, "base", "1m_qty")
