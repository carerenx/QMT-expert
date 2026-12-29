# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_priority259.py"""
from unittest import TestCase

from check_priority259 import arrange, measure, reason


def point(price=10., ref=10., volume=1000):
    return dict(close=price, ref=ref, volume=volume)


class TestPriority(TestCase):
    def test_failures_and_recovery(self):
        self.assertEqual(reason(point(90., 85.)), "price")
        self.assertEqual(reason(point(89.99, 85.)), "ok")
        self.assertEqual(reason(point(3., 3.)), "price")
        self.assertEqual(reason(point(9., 10., 0)), "move+volume")
        self.assertEqual(reason(point(13.44, 14.89)), "move")
        with self.assertRaises(ValueError):
            reason(point(volume=float("nan")))

    def test_order_does_not_change_the_original(self):
        plan = dict(dip=list("abcd"), jump=list("dcba"))
        previous = dict(a=106.38, b=90.01, c=10., d=10.)
        early = dict(a=point(82.36, 81.6), b=point(90.05, 90.), c=point(volume=0), d=point())
        result = arrange(plan, previous, early)
        self.assertEqual(result["original"], plan)
        self.assertEqual(result["possible"]["dip"], list("bcda"))
        self.assertEqual(result["previous"]["dip"], list("cdab"))
        self.assertEqual(result["early"]["dip"], list("adbc"))
        self.assertEqual(result["early"]["jump"], list("dacb"))
        self.assertEqual(plan["dip"], list("abcd"))

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            arrange(dict(dip=["a"], jump=["a"]), dict(a=10.), {})
        with self.assertRaises(ValueError):
            arrange(dict(dip=["a"], jump=["b"]), {}, {})

    def test_ordered_and_membership_metrics_are_different(self):
        order = list("abcdefghijk")
        counts = measure(order, list("bacde"))
        self.assertEqual(counts["exact"], 0)
        self.assertEqual(counts["hits"], 5)
        self.assertEqual(measure(order, list("abcjk")), dict(exact=0, hits=3, outside=1, missed=1, depth=11))
        with self.assertRaises(ValueError):
            measure(order, list("aaaab"))
