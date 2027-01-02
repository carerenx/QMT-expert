# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_rotate339.py
# V339.md。机会间隔、等候、重复日期、回撤方向和名次。
from unittest import TestCase

from rotate339 import calendar, compare, rotate


class Rotation(TestCase):
    def test_wrap(self):
        self.assertEqual(rotate(list("abcde"), [1, 3]),
                         [list(x) for x in ("bd", "ce", "ad", "be", "ac")])

    def test_invalid(self):
        for events, kept in [([], []), (["x", "x"], [0]), (["x"], [1]), (["x"], [0, 0])]:
            with self.assertRaises(ValueError):
                rotate(events, kept)

    def test_previous_target(self):
        days = list(range(22))
        signals = {i: ("dip" if i == 6 else "jump", ["a"]*5) for i in days}
        self.assertEqual(calendar(days, signals), ([0, 3, 18, 21], [2, 3]))

    def test_rank_drawdown(self):
        rows = [dict(cash=100, scenario="test", early=0, late=1, fees=1, gross=1000, buy_trades=1,
                     shift=i, final=cash, dd=risk)
                for i, (cash, risk) in enumerate([(105, -6), (110, -9), (105, -5), (104, -4)])]
        result = compare(rows)
        self.assertEqual(result["rank"], 2)
        self.assertEqual(result["tied"], 1)
        self.assertEqual(result["at_least"], 1)
        self.assertEqual(result["dd_edge"], -1)
