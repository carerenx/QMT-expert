# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_prices322.py
import unittest

from prices322 import average
from prices322 import diff
from prices322 import price


class Prices(unittest.TestCase):
    def test_ex_date(self):
        rows = {"a": dict(open=10, close=10, dividend=2, ref=8),
                "b": dict(open=9, close=10, dividend=1, ref=9)}
        self.assertAlmostEqual(price(rows, ["a", "b"])[0], 0.)
        self.assertEqual(price(rows, ["a", "b"], True), (None, "disputed"))
        self.assertEqual(price(rows, ["a", "c"]), (None, "open"))
        self.assertEqual(price(rows, ["a", "missing", "b"])[1], "interior")

    def test_no_reweight(self):
        values = dict(a=1, b=0, c=0, d=10, e=-3, f=None)
        self.assertIsNone(average(values, "abcdef"))
        self.assertIsNone(diff("abcde", "abcdf", values))
        values["f"] = 2
        self.assertEqual(diff("abcde", "abcdf", values), 1.)
        self.assertEqual(diff("abcde", "edcba", values), 0.)
