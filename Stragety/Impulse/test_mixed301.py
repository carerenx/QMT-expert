# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_mixed301.py。见V301.md。"""
from itertools import product
import unittest

import check_mixed301 as audit


class MixedTests(unittest.TestCase):
    def test_jump_expires(self):
        jumps = [{0, 2}]*11
        self.assertEqual(audit.active(jumps), {9, 10})
        self.assertEqual(audit.combine(jumps, [{0}]*11, {9, 10}), {0})
        self.assertEqual(audit.combine(jumps, [{0}]*11, {10}), {0, 1})

    def test_first_dip_still_matters(self):
        days = [{0, 11}]+[{0}]*10
        self.assertEqual(audit.active(days), {0})
        self.assertEqual(audit.combine(days, [{0}]*11, {9, 10}), {0, 1})
        self.assertEqual(audit.combine(days, [{0}]*11, {0}), {0})

    def test_point_and_range_differ(self):
        prices = [(10, 10)]*20
        daily = ("20240202", 9.40, 10.60)
        for px, expected in ((9.60, {0, 11}), (10.25, {0, 2}), (10.13, {0})):
            self.assertEqual(audit.intraday(prices, 19, daily, (daily[0], px, px)), expected)
        for point in (("20240201", 10, 10), (daily[0], 10, 10.01), (daily[0], 9, 9)):
            with self.assertRaises(ValueError):
                audit.intraday(prices, 19, daily, point)

    def test_conflict(self):
        with self.assertRaises(ValueError):
            audit.combine([{0}]*11, [{0, 2}]*11, set())
        with self.assertRaises(ValueError):
            audit.combine([{0}]*11, [{0}]*11, {11})
        with self.assertRaises(ValueError):
            audit.active([{0}]*10)

    def test_duplicate_remaining_periods(self):
        daily = [{0, 11}, {0, 11}]+[{0}]*7+[{0, 2}, {0, 2}]
        empty = [{0}]*11
        self.assertEqual(audit.combine(daily, empty, {9, 10}), {0, 1, 2})
        self.assertEqual(audit.combine(daily, empty, {0, 1}), {0, 1, 2})
        self.assertEqual(audit.combine(daily, empty, audit.active(daily)), {0})

    def test_subsets(self):
        daily = [{0, 2}, {0, 11}, {0}, {0, 11, 2}]*2+[{0, 2}, {0, 11}, {0, 2}]
        full = [{0}]*10+[{0, 2}]
        minimal = audit.combine(daily, full, audit.active(daily))
        self.assertEqual(minimal, audit.combine(daily, full, audit.ALL))
        maximal = audit.combine(daily, full, set())
        for mask in product((0, 1), repeat=11):
            retain = {i for i, bit in enumerate(mask) if bit}
            self.assertTrue(minimal <= audit.combine(daily, full, retain) <= maximal)
