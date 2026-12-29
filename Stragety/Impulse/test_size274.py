# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_size274.py. No network. See V274.md."""
import datetime
import unittest

from check_qmt253 import strategy
from check_size274 import calculate, condition, coverage_change, size_terms
from test_depth273 import five


class TestSizes(unittest.TestCase):
    def setUp(self):
        self.q = strategy()
        self.names = self.q.STOCKS[:5]
        self.day = "2026-12-29"
        self.data = dict(close=10., ref=10., volume=100000)
        self.quotes = {c: dict(self.data) for c in self.names}
        self.end = datetime.datetime(2026, 12, 29, 10, 10, 2)

    def book(self, tick, close=10.):
        name = self.names[0]
        return self.q.book_rows({self.q.symbol(name): tick}, {name: dict(self.data, close=close)},
                                self.end, 1)[name]

    def test_odd_exit_is_not_rounded_to_zero(self):
        self.assertTrue(size_terms(23700, 60)["above"])
        self.assertTrue(size_terms(6100, 60)["below"])
        with self.assertRaises(ValueError):
            size_terms(5900, 60)

    def test_cash_and_cap_are_separate(self):
        first = self.names[0]
        self.quotes[first]["volume"] = 15000
        self.quotes[self.names[1]]["volume"] = 9999
        terms = calculate(self.q, self.day, "jump", self.names, self.quotes)
        self.assertEqual(terms[first]["qty"], 100)
        self.assertEqual(terms[first]["unrequested"], 800)
        self.assertEqual(terms[self.names[1]]["qty"], 0)
        self.assertEqual(terms[self.names[2]]["qty"], 900)
        dip = calculate(self.q, self.day, "dip", self.names, self.quotes)
        self.assertEqual(dip[first]["demand"], 400)

    def test_cash_does_not_promise_one_lot(self):
        for code in self.names:
            self.quotes[code].update(close=80., ref=80.)
        result = calculate(self.q, self.day, "dip", self.names, self.quotes)
        self.assertEqual(sum(v["qty"] for v in result.values()), 0)
        self.assertTrue(all(v["round_shares"] == 1000 for v in result.values()))
        with self.assertRaises(ValueError):
            calculate(self.q, self.day, "jump", self.names[:-1], self.quotes)

    def test_first_or_five_levels_can_change(self):
        for size in ([1, 2, 97, 200, 100], [1, 1, 1, 1, 1]):
            tick = dict(five(), askVol=size)
            r = self.book(tick)
            result = coverage_change(self.q, r, r, dict(qty=100, round_shares=1000, limit=1010), tick)
            self.assertTrue(result["lots_top_gain"])
            self.assertEqual(result["lots_full_gain"], size[1] == 1)
            self.assertFalse(result["shares_top_gain"])

    def test_price_failure_is_not_size_failure(self):
        tick = five()
        for price, status in [(9.90, "unreachable"), (10.2, "outside")]:
            r = self.book(tick, price)
            result = coverage_change(self.q, r, r, dict(qty=100, round_shares=1000, limit=r["limit"]), tick)
            self.assertEqual(result["status"], status)
            self.assertFalse(result["lots_full_gain"])
            self.assertFalse(result["lots_top_gain"])

    def test_pair_exclusion_and_original_price(self):
        def make(minute):
            rows = {}
            values = {}
            ticks = {}
            for i, c in enumerate(self.names):
                end = self.end.replace(minute=minute).isoformat()
                rows[c] = dict(status="ok", day=self.day, clock=1000+minute, label=1009, lots=10, end=end)
                values[c] = dict(reference=10., close=10., volume=100000)
                ticks[c] = five(minute)
            return dict(rows=rows, values=values, ticks=ticks)
        a = make(10)
        b = make(11)
        b["rows"][self.names[0]]["status"] = "prior"
        b["values"][self.names[1]]["reference"] = 10.1
        b["values"][self.names[2]]["close"] = 9.9
        checks = condition(self.q, 1009, a, b, "jump", self.names)
        self.assertEqual([r["pair"] for r in checks[:4]], ["untimed"]*2+["reference_changed"]*2)
        self.assertEqual(checks[5]["limit"], 1010)
        self.assertEqual(checks[5]["lots_trial"], 3)
