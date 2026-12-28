# -*- coding: utf-8 -*-
# 离线测试 python -m unittest discover -s Stragety/Impulse -p "test_budget250.py"。见V250.md。
from collections import defaultdict
from types import SimpleNamespace
import unittest

import numpy as np
import pandas as pd

from check_budget250 import affordable, traces
from snapshot_quantity_core import lots


class SnapshotBudgetTest(unittest.TestCase):
    def test_minimum_and_proportional_commission(self):
        for price, size in [(10., 100), (87., 500), (16.95, 600)]:
            gross = price*size
            cost = gross*1.00152+max(5., gross*.0003)
            for f in (lots, affordable):
                self.assertEqual(f(cost+.01, price), size)
                self.assertEqual(f(cost-.01, price), size-100)
        self.assertEqual(lots(10172.91, 16.95), 500)
        self.assertEqual(lots(1715.08, 17.02), 100)
        self.assertEqual(lots(1715.08, 17.12), 0)

    def test_bad_budget(self):
        for cash, price in ((float("nan"), 10.), (1000., 0.), (-1., 1.)):
            with self.assertRaises(ValueError):
                lots(cash, price)

    def test_other_pending_order_and_snapshot_volume(self):
        d = "2023-01-09"
        bars = np.ones((1, 80, 1, 6))
        bars[:,:,:,3] = 10.
        bars[:,:,:,4] = 10000.
        bars[0, 50:, 0, 4] = 9999.
        m = SimpleNamespace(days=pd.DatetimeIndex([d]), codes=["603899"], bars=bars,
                            reference=np.array([[10.]]))
        row = SimpleNamespace(day=d, code="603899", time=41, age=2, budget=2100., limit=10.1,
                              possible=200, capacity=100, orders=1, remaining=1093., bought=100, peak=100)
        orders = [SimpleNamespace(minute=41, code=c, submit=100, limit=10.1, qty=q)
                  for c, q in [("603899", 100), ("002157", 0)]]
        fills = defaultdict(list)
        fills[41, "603899"].append(SimpleNamespace(qty=100, detail=43, price=10., fee=7.))
        output = list(traces(m, row, orders, fills))
        self.assertEqual(output[2]["pending"], "002157")
        self.assertEqual(output[11]["pending"], "")
        self.assertEqual(output[11]["capacity"], 0)
        with self.assertRaises(AssertionError):
            list(traces(m, row, orders[:1], fills))


if __name__ == "__main__":
    unittest.main()
