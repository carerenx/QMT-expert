# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_skipped330.py
import unittest
from types import SimpleNamespace

import numpy as np

from skipped330 import attribution
from skipped330 import eligible_cases


class MissedWindow(unittest.TestCase):
    def test_separate_dates(self):
        dates = [dict(day="a", mode="dip"), dict(day="b", mode="jump"), dict(day="c", mode="jump")]
        starts = [dict(first="a", skipped=""), dict(first="", skipped="b c"), dict(first="", skipped="c")]
        result = eligible_cases(dates, starts)
        self.assertEqual(set(result[0]), {"b", "c"})
        self.assertEqual(result[1], {"b": 1, "c": 1})

    def test_enforce_round_trip(self):
        desk = SimpleNamespace(m=SimpleNamespace(bars=np.full((2, 241, 1, 6), 10.)),
                               days=["d1", "d2"], index={"a": 0})
        row = dict(settled=1, fees=10, net=90)
        trades = [dict(day="d1", code="a", qty=100, side=1, price=10, fee=5),
                  dict(day="d2", code="a", qty=100, side=-1, price=11, fee=5)]
        result = attribution(trades, desk, row)
        self.assertEqual(result["ten_gross"], 0)
        self.assertEqual(result["execution"], 100)
        with self.assertRaises(AssertionError):
            attribution(trades[:1], desk, row)
