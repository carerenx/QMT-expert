# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_clock299.py。见V299.md。
from itertools import product
import unittest

import check_clock299 as checker


class ClockTests(unittest.TestCase):
    def setUp(self):
        self.prior = [(10, 10)]*20
        self.last = ("2026-12-31", 9.50, 10.50)
        self.report = dict(conditional="cash", orders_allowed=False, hold_state="unknown", qualified=90,
                           five=dict(conditional="cash", qualified=90))

    def test_branches_expire(self):
        self.assertEqual(checker.forward([{0}]*11), {0})
        self.assertEqual(checker.forward([{0}]*10), {0, 1})
        self.assertEqual(checker.forward([{0}]*10+[{0, 2}]), {0, 2})
        self.assertEqual(checker.forward([{0, 2, 11}]*11), checker.FULL)

    def test_cross_check(self):
        cases = ({0}, {0, 11}, {0, 2}, {0, 11, 2})
        for subset in product(cases, repeat=5):
            sequence = list(subset)+[{0}]+list(reversed(subset))
            self.assertEqual(checker.forward(sequence), checker.direct(sequence))

    def test_equality_kept(self):
        self.assertEqual(checker.possible(self.prior, 19, 9.6, 10.25), {0, 11, 2})
        self.assertEqual(checker.possible(self.prior, 19, 9.61, 10.24), {0})
        with self.assertRaises(ValueError):
            checker.possible(self.prior, 19, 9.61, 9.9)

    def test_two_valid_prices(self):
        self.assertEqual(checker.tighten(self.prior, self.last, (10, 1, 10, 10.1), self.report), {0})

    def test_wrong_or_conflicting(self):
        for q in ((10, 0, 10, 10), (9, 1, 10, 10), (10, 1, 10, 10.25), (10, 1, 10, 10.33)):
            with self.assertRaises(ValueError):
                checker.tighten(self.prior, self.last, q, self.report)
        with self.assertRaises(ValueError):
            checker.tighten(self.prior, ("2026-12-30", 9.5, 10.5), (10, 1, 10, 10), self.report)
        with self.assertRaises(ValueError):
            checker.tighten(self.prior, self.last, (10, 1, 10, 10.4),
                            dict(self.report, five=dict(conditional="jump", qualified=90)))

    def test_incomplete_calendar(self):
        with self.assertRaises(ValueError):
            checker.table(["2026-12-17"]*20, self.prior, [self.last]*11)
        with self.assertRaises(ValueError):
            checker.direct([{0}]*10)
