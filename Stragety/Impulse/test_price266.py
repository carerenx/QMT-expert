# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_price266.py. See V266.md."""
from decimal import Decimal, ROUND_HALF_UP
import unittest

import pandas as pd

from check_price266 import FIELDS, boundary, cents, cushion, proxies, summary, threshold


class TestPriceRange(unittest.TestCase):
    def test_decimal_check(self):
        for base in range(1, 12001):
            buy = max(Decimal(base) * Decimal("1.02"), base + 10)
            sell = max(1, min(Decimal(base) * Decimal(".98"), base - 10))
            self.assertEqual(boundary(1, base), int(Decimal(buy).quantize(1, rounding=ROUND_HALF_UP)))
            self.assertEqual(boundary(-1, base), int(Decimal(sell).quantize(1, rounding=ROUND_HALF_UP)))

    def test_reverse_range(self):
        for limit in range(1, 12001):
            for side in (-1, 1):
                base = threshold(side, limit)
                self.assertGreaterEqual(cushion(side, limit, base), 0)
                if base > 1 or side < 0:
                    self.assertLess(cushion(side, limit, base-side), 0)

    def test_sell_stress(self):
        self.assertEqual(threshold(-1, 1754), 1790)
        self.assertEqual(cushion(-1, 1754, 1782), 8)
        self.assertEqual(cushion(-1, 1754, 1790), 0)
        self.assertEqual(cushion(-1, 1754, 1792), -2)
        self.assertEqual(cushion(1, 310, 300), 0)

    def test_volume_and_sides(self):
        valid = [10, 11, 9, 10, 100]
        empty = [0] * 5
        self.assertEqual(proxies(1, valid, empty, empty), dict(origin=1000))
        with self.assertRaises(ValueError):
            proxies(1, empty, valid, valid)
        for side in (1, -1):
            out = proxies(side, valid, valid, valid)
            self.assertEqual(out["adverse"], 1000 - side*100)
            self.assertEqual(out["one_tick"], 1000 + side)

    def test_bad_inputs(self):
        for bad in [0, -1, 1.011, float("nan"), float("inf")]:
            with self.assertRaises(ValueError):
                cents(bad)
        with self.assertRaises(ValueError):
            boundary(0, 100)

    def test_counts_exclude_unknown(self):
        def row(value, qty):
            data = dict(day="2025-01-02", side="buy", filled=qty)
            data.update({f+"_margin": value for f in FIELDS})
            return data
        total = summary(pd.DataFrame([row(-1, 0), row(-1, 100), row(None, 100), row(0, 100)])).iloc[0]
        self.assertEqual(total.before_known, 3)
        self.assertEqual(total.before_outside, 2)
        self.assertEqual(total.before_filled, 1)
