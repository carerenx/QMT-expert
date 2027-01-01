# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_gap320.py
from decimal import Decimal as D
import unittest

import gap320 as gap


class GapChecks(unittest.TestCase):
    def test_closed_boundaries(self):
        self.assertEqual(gap.possible(4, 5, 4, 5), ["flat"])
        self.assertEqual(gap.possible(3, 6, 4, 5), ["dip", "flat", "jump"])
        self.assertEqual(gap.possible(5, 5, 5, 5), ["flat"])

    def test_dip_priority_when_price_conditions_overlap(self):
        self.assertEqual(gap.possible(4, 4, 5, 3), ["dip"])
        self.assertEqual(gap.possible(5, 5, 5, 3), ["jump"])
        self.assertEqual(gap.possible(4, 5, 5, 3), ["dip", "jump"])

    def test_invalid(self):
        for low, high in [(0, 1), (5, 4)]:
            with self.assertRaises(ValueError):
                gap.possible(low, high, 2, 3)

    def test_trading_window(self):
        dates = gap.relevant_days()
        self.assertEqual((dates[0], dates[-3], dates[-1]), ("2026-10-14", "2026-10-26", "2026-10-28"))
        self.assertEqual(dates[-4], "2026-10-23")
        self.assertEqual(len(dates), 11)

    def test_unadjusted_windows(self):
        prices = list(map(D, "10 11 12 13 14 15 16 14 13 12".split()))
        model = gap.native()
        check = gap.diagnose(prices, D("10"), D("11"), model)
        self.assertEqual(check["dip_below"], D("9.6"))
        self.assertEqual(check["jump_above"], D("14.35"))
        self.assertEqual(check["price_modes"], "flat")
        self.assertEqual(check["clock"], "0")

    def test_native_equality_is_conservative(self):
        check = gap.diagnose([D("4")]*10, D("3.84"), D("4.10"), gap.native())
        self.assertEqual(check["price_modes"], "flat")
        self.assertEqual(check["clock"], "0 2 11")
