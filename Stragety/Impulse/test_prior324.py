# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_prior324.py
import unittest

from prior324 import comparison
from prior324 import screens
from watch324 import prep


class PriorChange(unittest.TestCase):
    def setUp(self):
        self.names = list("abcdef")
        self.past = {c: [(10, 10, 1e8, 1)]*20 for c in self.names}
        self.past["a"][-1] = (11, 10, 1e8, 1)
        self.q = {c: dict(volume=1, close=10, ref=10) for c in self.names}

    def test_qualified_again(self):
        row = comparison(screens(self.names, self.past, self.q), "dip", "")
        self.assertEqual(row["back_targets"], "a")
        self.assertEqual(row["strict_hit"], 4)
        self.assertEqual(row["wide_hit"], 5)

    def test_trade_filter_unchanged(self):
        self.q["a"]["volume"] = 0
        row = comparison(screens(self.names, self.past, self.q), "dip", "")
        self.assertEqual(row["back_targets"], "")
        self.assertEqual(row["strict_hit"], 5)
        self.assertEqual(row["wide_hit"], 4)

    def test_watch_does_not_delete(self):
        dates = [f"2026-12-{i:02d}" for i in range(12, 32)]
        book = {c: {d: dict(close=p[0], ref=p[1], amount=p[2], volume=p[3])
                    for d, p in zip(dates, self.past[c], strict=True)} for c in self.names}
        book["b"][dates[-1]]["volume"] = 0
        records = {r["code"]: r for r in prep(book, self.names, dates, set())}
        self.assertEqual(len(records), 6)
        self.assertEqual(records["a"]["dip_rank"], 1)
        self.assertEqual(records["a"]["large_move"], 1)
        self.assertEqual(records["b"]["priority"], 0)
        with self.assertRaises(AssertionError):
            prep(book, self.names, dates, {"b"})
