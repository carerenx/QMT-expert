# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_capital332.py
# V332.md。离线复核配对、期末金额及整手差异。
import unittest

from capital332 import difference, history, OFFSETS, result


def example(quantity=100, day="20260401"):
    fill = dict(side=1, deals={"42": [quantity, 10., 5.]})
    return dict(day=day, orders={"order": fill, "empty": dict(side=1, deals={})})


class Comparison(unittest.TestCase):
    def test_symmetric(self):
        self.assertEqual(OFFSETS[0], 0)
        self.assertEqual(set(OFFSETS), {-x for x in OFFSETS})
        self.assertEqual(len(set(OFFSETS)), 9)

    def test_difference(self):
        a = history([example()])
        b = history([example(200)])
        self.assertEqual(difference(a, b), (1, "20260401"))
        self.assertEqual(difference(a, {}), (1, "20260401"))
        self.assertEqual(difference(a, history([example(day="20260331")])), (2, "20260331"))
        self.assertEqual(difference(a, a), (0, ""))
        self.assertEqual(len(a), 1)

    def test_subtract_principal(self):
        r = dict(start="20260401", end="20260407", fills=1, orders=2, cash=30000, scenario="base",
                 final=30075., dd=-1.)
        references = {}
        result("continuous", 30000, r, [example()], references)
        r.update(cash=29999, final=30074.)
        observed = result("continuous", 30000, r, [example()], references)
        self.assertEqual(observed["net_change"], 0)
        self.assertEqual(observed["net"], 75)
        r["final"] -= .01
        with self.assertRaises(AssertionError):
            result("continuous", 30000, r, [example()], references)
