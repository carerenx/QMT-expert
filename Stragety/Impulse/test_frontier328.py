# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_frontier328.py
from itertools import product
from math import comb
import unittest

from confirm328 import advance
from frontier328 import extent
from frontier328 import front
from frontier328 import list_count
from frontier328 import valid


class Bounds(unittest.TestCase):
    def test_price_interval(self):
        for ref in [2.96, 3.1, 10., 89., 91.3]:
            for lo, hi in [(295, 303), (300, 300), (906, 910), (1000, 1101), (8901, 9035), (9000, 9562)]:
                allowed = [valid(k/100, ref) for k in range(lo, hi+1)]
                label = "must" if all(allowed) else "may" if any(allowed) else "out"
                self.assertEqual(extent(lo/100, hi/100, ref, 1), label)
        self.assertEqual(extent(10, 10, 10, 0), "out")

    def test_exact_count(self):
        for choices in product(("out", "may", "must"), repeat=4):
            flags = dict(enumerate(choices+("must",)*6))
            for missed in (0, 1):
                brute = set()
                for present in product((0, 1), repeat=4):
                    included = [c for c in flags if flags[c] == "must" or
                                (flags[c] == "may" and present[c])]
                    for skip in [None]+(included if missed else []):
                        brute.add(tuple(k for k in included if k != skip)[:5])
                self.assertEqual(front(flags, flags, missed), brute)
                self.assertEqual(list_count(flags, flags, missed), len(brute))

    def test_large(self):
        flags = {n: "may" if n < 70 else "must" for n in range(76)}
        # Select j fixed names among the first j+1 and take all others from the 70 optional ones.
        expected = sum((j+1)*comb(70, 5-j) for j in range(6))
        self.assertEqual(list_count(flags, flags, 1), expected)

    def test_held(self):
        state = {(1, ("a_jump",)): 1}
        self.assertEqual(advance(state, ["cash", "dip"], "b", False), {(0, ("a_jump",)): 2})
        self.assertEqual(advance({(0, ("a_jump",)): 1}, ["jump"], "b", True), {(0, ("a_jump",)): 1})
