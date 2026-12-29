# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_reserve260.py"""
from unittest import TestCase

from check_reserve260 import flags, lists


class TestReserve(TestCase):
    def test_exact_bounds(self):
        for px in (9.07, 10.93, 90., 3.):
            self.assertFalse(flags(dict(close=px, volume=1., ref=10. if px < 20 and px > 3 else px)))
        self.assertTrue(flags(dict(close=9.08, volume=1., ref=10.)))
        self.assertFalse(flags(dict(close=9.08, volume=0., ref=10.)))
        with self.assertRaises(ValueError):
            flags(dict(close=9.081, volume=1., ref=10.))

    def test_recovery_before_first_five(self):
        rank = list("abcdefghijklm")
        result = lists(rank, set(rank[1:]), set(rank))
        self.assertEqual(result["early"], list("bcdefghijk"))
        self.assertEqual(result["reserve"], list("bcdefaghij"))
        self.assertEqual(result["original"], rank[:10])

    def test_exclusion_and_shortfalls(self):
        rank = list("abcdefghijklm")
        result = lists(rank, {"c"}, set("bcde"))
        self.assertEqual(result["reserve"], list("cbde"))
        self.assertEqual(result["possible_today"], list("bcde"))
        self.assertEqual(result["early"], list("cabdefghij"))
        with self.assertRaises(ValueError):
            lists(rank, set("ab"), {"b"})

    def test_reserve_can_displace_an_actual_candidate(self):
        rank = list("abcdefghijklm")
        result = lists(rank, set(rank[5:]), set(rank))
        self.assertEqual(result["reserve"], list("fghijabcde"))
        self.assertIn("k", result["early"])
        self.assertNotIn("k", result["reserve"])
