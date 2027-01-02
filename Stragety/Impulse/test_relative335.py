# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_relative335.py
# 见V335.md。核对持仓现金、隔夜贡献、排除前五的等额对照以及真实分钟资格。
from types import SimpleNamespace
import unittest

import numpy as np

from market335 import eligible
from relative335 import daily, path


class Attribution(unittest.TestCase):
    def test_ex_dates(self):
        bars = np.ones((4, 46, 1, 6))
        bars[:, :, :, :4] = 10.
        bars[:, :, :, 5] = 10.
        m = SimpleNamespace(bars=bars, close=np.array([[10.], [9.], [5.], [5.]]),
                            split=np.array([[1.], [1.], [2.], [1.]]),
                            div=np.array([[3.], [.8], [0.], [.1]]))
        m.bars[1, 1, 0, 0] = 9.
        m.bars[2, 1, 0, 0] = 4.5
        m.bars[3, 1, 0, 0] = 4.9
        m.bars[3, 40, 0] = [5., 5., 5., 5., 1., 5.]
        result = path(m, 0, 0, 41)
        self.assertEqual(result["pct"], 10.)
        self.assertEqual(result["overnight"], -2.)
        self.assertEqual(result["inside"], 12.)
        self.assertEqual(result["cash"], 1.)
        self.assertEqual(result["issues"], "")

    def test_exclude_self(self):
        rows = []
        for k in range(12):
            pct = 12. if not k else 3. if k <= 5 else -2.
            rows.append(dict(code="510300" if not k else str(k), pct=pct, overnight=pct,
                             inside=0., later=pct, issues=""))
        result = daily("20251231", rows, set())
        self.assertEqual(result["others"], 6)
        self.assertEqual(result["gap_pct"], 5.)
        self.assertEqual(result["fund_pct"], 12.)
        self.assertEqual(result["others_down_pct"], 100.)

    def test_eligibility(self):
        self.assertTrue(eligible(10., 10., 1, [1e8]*20))
        for p, ref, vol in [(10., 10., 0), (3., 3., 5), (90., 90., 8), (20., 18., 2)]:
            self.assertFalse(eligible(p, ref, vol, [1e8]*20))
        self.assertFalse(eligible(10., 10., 5, [1e8-1]*20))
