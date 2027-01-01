# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_pulse326.py
import unittest

import pulse326 as p


class PriceTests(unittest.TestCase):
    def test_strict_thresholds(self):
        self.assertEqual(p.identify(3840, 4000, 4000), "cash")
        self.assertEqual(p.identify(3839, 4000, 4000), "dip")
        self.assertEqual(p.identify(4100, 4000, 4000), "cash")
        self.assertEqual(p.identify(4101, 4000, 4000), "jump")
        self.assertEqual(p.identify(3900, 4100, 3700), "dip")

    def test_all_ticks(self):
        self.assertEqual(p.choices(3839, 4101, 4000, 4000), ["cash", "dip", "jump"])
        self.assertEqual(p.choices(3899, 3901, 4100, 3700), ["dip"])
        with self.assertRaises(AssertionError):
            p.choices(5, 4, 3, 3)

    def test_counter_needs_unanimity(self):
        result = p.update({((0, 2), "")}, ["jump"], p.native())
        self.assertEqual(result, ({((1, 2), "")}, {"-"}))
        result = p.update({((0,), "")}, ["jump", "cash"], p.native())
        self.assertEqual(result, ({((2,), "jump"), ((0,), "")}, {"jump", "-"}))

    def test_not_reset_while_held(self):
        self.assertEqual(p.update({((8,), "dip")}, ["cash", "jump", "dip"], p.native()),
                         ({((7,), "dip")}, {"-"}))

    def test_bad_quote(self):
        with self.assertRaises(AssertionError):
            p.quote(dict(open=5, high=4, close=3, low=2, amount=10, volume=1))
        with self.assertRaises(AssertionError):
            p.tick(1.0001)
