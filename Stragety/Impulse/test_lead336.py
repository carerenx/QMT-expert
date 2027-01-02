# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_lead336.py
# V336.md。检验单日剔除、破同分和日期配对。
from unittest import TestCase

from lead336 import compare, sort_both, trim, values


class Ranking(TestCase):
    def test_single_maximum(self):
        self.assertAlmostEqual(trim([1.1]*2+[1.]*8), 1.1)
        self.assertAlmostEqual(trim([.9]*9+[.91]), .9**9)
        with self.assertRaises(AssertionError):
            trim([1.]*9)

    def test_same_order(self):
        scores = {str(n): [1.]*10 for n in range(9, 0, -1)}
        scores["9"][3] = 1.1
        groups = sort_both(scores, ["9"]+list("12345678"))
        self.assertEqual(groups["trim"], list("12345"))
        result = values("20220610", groups, {c: float(c) for c in scores}, "1m")
        self.assertEqual(result["overlap"], 4)
        self.assertAlmostEqual(result["change"], -.8)
        with self.assertRaises(AssertionError):
            sort_both(scores, list("123456789"))

    def test_incomplete(self):
        old = dict(start="20220610", scenario="base", cash=30000, dd=-1., net=0., orders=1,
                   fills=1, actions=0, days=4)
        reference = dict(old, new_net=0., new_dd=-1.)
        failed = compare(old, {"failure": "missing"}, reference)
        self.assertEqual(failed["after"], "")
        self.assertEqual(failed["failure"], "missing")
        checked = compare(old, dict(old, settled=1), reference)
        self.assertEqual(checked["after"], 0.)
