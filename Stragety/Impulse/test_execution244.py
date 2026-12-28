# -*- coding: utf-8 -*-
# 离线测试 python -m unittest discover -s Stragety/Impulse -p "test_execution244.py"。见V244.md。
from types import SimpleNamespace
import unittest

import numpy as np
import pandas as pd

from execution_review_core import check_order, limit_at


class MatchingTest(unittest.TestCase):
    def setUp(self):
        values = np.array([10., 10.1, 9.9, 10., 10000., 100000.])
        self.m = SimpleNamespace(days=pd.DatetimeIndex(["2026-01-12"]), codes=["002044"],
                                 reference=np.array([[10.]]), sell_tax=[.0005],
                                 bars=np.tile(values, (1, 111, 1, 1)))
        self.m.bars[0, 38, 0, 4] = 20000.
        self.m.bars[0, 37, 0, 3] = 10.05
        self.order = SimpleNamespace(date="2026-01-12", minute=40, code="002044", side=-1, submit=200,
                                     limit=9.90, qty=-200, fee=5+1980*.00202, price=9.9)
        self.legs = [SimpleNamespace(minute=t, qty=-100, price=9.9, fee=990*.00202+(5 if t == 40 else 0),
                                     detail=t+2) for t in (40, 41)]

    def test_age_cancel_and_receipt(self):
        check_order(self.order, self.legs, self.m, 2, 10, "sell")
        with self.assertRaises(AssertionError):
            check_order(self.order, self.legs, self.m, 3, 10, "sell")
        with self.assertRaises(AssertionError):
            check_order(self.order, self.legs, self.m, 2, 0, "sell")
        self.legs[1].fee += 5
        with self.assertRaises(AssertionError):
            check_order(self.order, self.legs, self.m, 2, 10, "sell")

    def test_cap_and_limit(self):
        self.assertEqual(limit_at(-1, 10.05, 10.), 9.95)
        self.assertEqual(limit_at(1, 10.05, 10.), 10.15)
        self.assertEqual(limit_at(1, 11., 10.), 10.95)
        with self.assertRaises(ValueError):
            limit_at(0, 10., 10.)
        self.order.submit = 300
        with self.assertRaises(AssertionError):
            check_order(self.order, self.legs, self.m, 2, 10, "sell")
