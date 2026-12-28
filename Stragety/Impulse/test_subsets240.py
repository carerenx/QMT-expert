# -*- coding: utf-8 -*-
# 离线验证 python -m unittest discover -s Stragety/Impulse -p "test_subsets240.py"。见V240.md。
from itertools import permutations
from math import factorial
import unittest

import numpy as np
import pandas as pd

from subset_effect_core import margin


class SubsetTest(unittest.TestCase):
    def test_all_orders_against_formula(self):
        days = ["2021-01-06", "2022-01-06", "2023-01-06", "2024-01-08", "2025-01-08"]
        names = list("ABCDEFG")
        values = np.random.default_rng(240).normal(size=(len(days), 128))
        pnl = pd.DataFrame(values, index=days)
        own = {c: pnl * 0. for c in names}
        own["B"].iloc[:, [m for m in range(128) if m & 2]] = 1.
        detail, ordered = margin(pnl, own, names, "strict")
        self.assertEqual(len(detail), 448)
        expected = np.zeros((len(days), 7))
        for perm in permutations(range(7)):
            mask = 0
            for i in perm:
                new = mask | (1 << i)
                expected[:, i] += (values[:, new]-values[:, mask]) / factorial(7)
                mask = new
        table = ordered.pivot(index="first", columns="code", values="net")
        np.testing.assert_allclose(table, expected, atol=1e-10, rtol=0)
        np.testing.assert_allclose(ordered[ordered.code == "B"].direct, 1.)
        np.testing.assert_allclose(ordered.net, ordered.other + ordered.direct)

    def test_absent_stock_cannot_earn(self):
        data = pd.DataFrame([[1., 1.], [2., 3.]], index=["2021-01-06", "2024-01-08"])
        with self.assertRaises(AssertionError):
            margin(data, {"A": data}, ["A"], "strict")

    def test_incomplete_background_is_not_zero(self):
        frame = pd.DataFrame([[1., float("nan")], [1., 0.]], index=["2021-01-06", "2024-01-08"])
        with self.assertRaises(AssertionError):
            margin(frame, {"A": frame}, ["A"], "strict")
