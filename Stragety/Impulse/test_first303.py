# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_first303.py。见V303.md。"""
from decimal import Decimal
from unittest import TestCase

from first_lot_core import allocate, cost, requirements


class Lots(TestCase):
    def setUp(self):
        self.quotes = {str(i): dict(ref=price, close=price, volume=10000)
                       for i, price in enumerate([5.06, 10.76, 75.90, 56.31, 17.77])}

    def verify(self, side, driver):
        spec = requirements(side, self.quotes)
        self.assertEqual(spec["branch"], driver)
        self.assertFalse(all(allocate(spec, spec["total"]-1).values()))
        self.assertTrue(all(allocate(spec, spec["total"]).values()))

    def test_two_constraints(self):
        self.verify("dip", "reserve")
        self.verify("jump", "cap")

    def test_equal_faster(self):
        for q in self.quotes.values():
            q.update(ref=10., close=10.)
        self.verify("jump", "equal")
        self.verify("dip", "equal")

    def test_cap_straddles(self):
        self.assertEqual(requirements("dip", self.quotes)["total"], 3425870)
        self.assertEqual(requirements("dip", self.quotes, True)["total"], 3713944)
        self.assertEqual(cost(Decimal(1000)), Decimal("1006.52"))

    def test_volume_not_cash(self):
        for volume in (0, 9999):
            self.quotes["2"]["volume"] = volume
            spec = requirements("dip", self.quotes)
            self.assertEqual(spec["thin"], ["2"])
            self.assertEqual(allocate(spec, 100000000)["2"], 0)

    def test_no_bad_price(self):
        self.quotes["2"]["close"] = float("nan")
        with self.assertRaises(ValueError):
            requirements("jump", self.quotes)

    def test_outside_not_assumed(self):
        self.quotes["1"]["outside"] = True
        self.assertEqual(requirements("jump", self.quotes)["invalid"], ["1"])
