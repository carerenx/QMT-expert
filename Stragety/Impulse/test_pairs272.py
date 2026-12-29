# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_pairs272.py. Local fixtures. V272.md."""
from copy import deepcopy
from datetime import datetime
import unittest

from check_pairs272 import coverage, evaluate, stats
from check_qmt253 import strategy
from public_book_core import decode, point
from public_book_core import evaluate as check
import test_public270 as sample


class TestPairs(unittest.TestCase):
    def setUp(self):
        self.raw = sample.fixture()
        self.ctx = strategy()
        self.end = datetime(2026, 12, 28, 10, 9, 3)
        quotes = decode(self.raw, sample.CODE, sample.DAY, 1008)
        self.tick = quotes[1]
        self.value = quotes[0]

    def test_four_distinct_failures(self):
        self.assertEqual(coverage(1, 1100, 1, self.tick)["status"], "outside")
        self.assertEqual(coverage(1, 1000, 1, self.tick)["status"], "unreachable")
        self.assertEqual(coverage(1, 1001, 2, self.tick)["status"], "short")
        missing = dict(self.tick, askPrice=[0.]*5, askVol=[0]*5)
        self.assertEqual(coverage(1, 1001, 1, missing)["status"], "empty")
        self.assertEqual(coverage(-1, 999, 2, self.tick)["status"], "short")

    def test_first_level_changes_full_depth_still_ok(self):
        for side in [1, -1]:
            rec = coverage(side, 1000+2*side, 2, self.tick)
            self.assertFalse(rec["first"])
            self.assertEqual(rec["status"], "ok")
            self.assertEqual(rec["depth"], 3)
            self.assertTrue(coverage(side, 1000+2*side, 1, self.tick)["first"])

    def test_same_volume_different_turnover(self):
        session = dict(prec="10", data=["1333 10 1200 1200000", "1334 10 1300 1300001"])
        value = point(session, sample.DAY, 1334)
        self.assertEqual(value["turnover"], 100001)
        self.assertEqual(value["volume"], 10000)
        r = check(self.ctx, self.raw, sample.CODE, sample.DAY, 1008, self.end)
        first = dict(rows={sample.CODE: r}, ticks={sample.CODE: self.tick}, values={sample.CODE: self.value})
        second = deepcopy(first)
        second["values"][sample.CODE]["turnover"] += 1
        result = stats(evaluate(first, second, 1008))
        self.assertEqual(result["positive"], 0)
        self.assertEqual(result["revised"], 1)

    def test_missing_clock_is_not_a_loss(self):
        item = dict(status="prior")
        first = dict(rows={sample.CODE: item})
        result = stats(evaluate(first, first, 1008))
        self.assertEqual(result["positive"], 0)
        self.assertEqual(result["untimed"], 1)
        self.assertEqual(result["sell_level1_lost"], 0)

    def test_zero_size_excluded(self):
        self.assertEqual(coverage(-1, 999, 0, self.tick)["status"], "zero")
        self.assertFalse(coverage(-1, 999, 0, self.tick)["first"])
