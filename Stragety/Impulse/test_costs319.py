# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_costs319.py
from decimal import Decimal as D
import unittest

import numpy as np

from costs319 import decompose
from stress_round314 import PLAN


class BreakdownTest(unittest.TestCase):
    def example(self, side):
        bars = np.full((115, 6), 10.)
        bars[39, 3] = 10.1
        bars[41, :5] = [10.2, 10.4, 10.1, 10.3, 20000]
        bars[42, :5] = [10.1, 10.2, 10., 10.1, 20000]
        prices = [10.4, 10.2] if side == 1 else [10.1, 10.]
        gross = 100*sum(prices)
        tax = 0 if side == 1 else .0005
        fees = 5 + gross*(.00152+tax)
        first = 5 + 100*prices[0]*(.00152+tax)
        order = dict(side=side, start=41, filled=200, gross=gross, fees=fees,
                     deals={"41": [100, prices[0], first], "42": [100, prices[1], fees-first]})
        return order, bars

    def test_multiple_partial_fills_one_minimum(self):
        args = self.example(1)
        out = decompose(*args, .0005, PLAN[0])
        self.assertEqual(out["commission"], -5)
        self.assertEqual(out["stamp"], 0)
        self.assertEqual(out["ten"], -2000)
        self.assertEqual(out["to_request"], -20)
        self.assertEqual(out["to_fill"], -20)
        self.assertEqual(out["range_cost"], -20)
        self.assertEqual(out["net"], D("-2068.1312"))

    def test_sell_benefits_from_rise(self):
        args = self.example(-1)
        out = decompose(*args, .0005, PLAN[0])
        self.assertEqual(out["to_request"], 20)
        self.assertEqual(out["to_fill"], 20)
        self.assertEqual(out["range_cost"], -30)
        self.assertEqual(out["stamp"], D("-1.005"))
        self.assertEqual(out["net"], D("2000.9398"))

    def test_empty_order(self):
        args = self.example(1)
        args[0].update(deals={}, fees=0., gross=0., filled=0)
        self.assertFalse(any(decompose(*args, .0005, PLAN[-1]).values()))

    def test_bad_totals_rejected(self):
        for field in ("gross", "fees", "filled"):
            args = self.example(1)
            args[0][field] += 1
            with self.assertRaises(AssertionError):
                decompose(*args, .0005, PLAN[0])

    def test_wrong_execution_price_rejected(self):
        args = self.example(1)
        args[1][41, 1] += .01
        with self.assertRaises(AssertionError):
            decompose(*args, .0005, PLAN[0])
