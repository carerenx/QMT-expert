# -*- coding: utf-8 -*-
# 离线测试 python -m unittest discover -s Stragety/Impulse -p "test_annual241.py"。见V241.md。
from itertools import product
import unittest

import numpy as np
import pandas as pd

from annual_additions_core import choose, exhaustive, freeze, in_cents


class AnnualTest(unittest.TestCase):
    def test_cross_year_not_scored(self):
        codes = list("ABCFEDG")
        dates = pd.DataFrame({"end": ["2023-12-21", "2024-01-04", "2025-02-06"]},
                             index=["2023-12-01", "2023-12-29", "2025-02-01"])
        pnl = pd.DataFrame(0., index=dates.index, columns=codes)
        pnl.iloc[0, 3] = 7.
        pnl.iloc[0, 2] = -4.
        pnl.iloc[1:, 5] = 10000.
        amount = pd.DataFrame(1., columns=codes, index=pd.to_datetime(["2023-01-03", "2023-12-29", "2024-01-02"]))
        amount.iloc[-1, 5] = 10000.
        a = choose(2024, dates, pnl, amount, codes)
        b = choose(2024, dates.iloc[:2], pnl.iloc[:1], amount.iloc[:2], codes)
        self.assertEqual(a, b)
        self.assertEqual(a[0]["training"], 1)
        self.assertEqual(a[0]["unfinished"], 1)
        self.assertEqual(a[0]["history_rank"], 2)
        self.assertEqual(a[5]["prior_net"], 0.)
        self.assertEqual(a[5]["annual_rank"], 6)
        with self.assertRaises(AssertionError):
            choose(2024, dates, pnl * np.nan, amount, codes)
        with self.assertRaises(AssertionError):
            freeze(pd.DataFrame(a), codes)

    def test_rounding_and_ties(self):
        self.assertEqual(in_cents(-.005), -1)
        self.assertEqual(in_cents(1.004), 100)
        self.assertEqual(in_cents(1.005), 101)
        values = [[1, 2, 2], [3, 5, -1], [0, 0, 3]]
        self.assertEqual(sorted(exhaustive(values)), sorted(map(sum, product(*values))))
        with self.assertRaises(AssertionError):
            exhaustive([[4, np.nan]])
