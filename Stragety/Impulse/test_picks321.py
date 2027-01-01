# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_picks321.py
import unittest

import capture321
from picks321 import calculate
from picks321 import independent
from picks321 import ranks


class PriorPicks(unittest.TestCase):
    def setUp(self):
        self.days = [f"2026-08-{v:02d}" for v in range(1, 21)]
        self.book = {c: {d: dict(ref=10., close=10., amount=1e8, volume=100) for d in self.days}
                     for c in ("000001", "600000")}

    def test_exclusions_and_future(self):
        self.book["000001"]["2026-08-21"] = {}
        view = calculate(self.book, self.days, set())
        self.assertEqual(ranks(reversed(self.book), view[0], "dip"), ["000001", "600000"])
        del self.book["000001"][self.days[0]]
        self.assertEqual(calculate(self.book, self.days, {"600000"}), ({}, ["000001", "600000"]))

    def test_prior_price_and_move(self):
        for p in (3., 90., 11., 9.):
            self.book["000001"][self.days[-1]]["close"] = p
            self.assertEqual(list(calculate(self.book, self.days, set())[0]), ["600000"])

    def test_jump_period_and_double_check(self):
        self.book["000001"][self.days[9]]["close"] = 10.2
        self.book["000001"][self.days[10]]["close"] = 10.3
        view = calculate(self.book, self.days, set())[0]
        self.assertEqual(view["000001"]["jump"], 1.02)
        for mode in ("dip", "jump"):
            other = independent(self.book, self.days, self.book, set(), mode)
            self.assertAlmostEqual(other["000001"], view["000001"][mode])

    def test_cash_median(self):
        for day in self.days[:10]:
            self.book["000001"][day]["amount"] -= 1
        self.assertNotIn("000001", calculate(self.book, self.days, set())[0])

    def test_archived_list(self):
        self.assertEqual(len(capture321.targets()), 38)
        self.assertIn("002601", capture321.targets())
