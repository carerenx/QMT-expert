"""V119 offline tests. python -m unittest discover -s Stragety/Impulse -p test_missing119.py"""
import unittest
from Impulse_v119_missing import classify
from priority_core import request_order


class OrderingTests(unittest.TestCase):
    codes = ["510300","a","b","c","d","e","f"]
    ranks = dict(dip=["c","d","e"],jump=["e","d","c"])

    def test_opening_first(self):
        result = request_order(self.codes,{"f","b"},["b","a"],self.ranks)
        self.assertEqual(result,["510300","b","f","a","c","e","d"])

    def test_direction(self):
        result = request_order(self.codes,{"f"},["b"],self.ranks,"jump")
        self.assertEqual(result,["510300","f","b","e","d","c","a"])

    def test_reject(self):
        with self.assertRaises(ValueError):
            request_order(self.codes,{"x"},[],self.ranks)
        with self.assertRaises(ValueError):
            request_order(self.codes,set(),[],self.ranks,"cash")

    def test_missing(self):
        for code,label in zip(self.codes,["etf","exit","selection","carry","unaffected","unaffected","unaffected"],strict=True):
            self.assertEqual(classify({code},{"a","b"},{"a","c"},{"b","c"}),label)
