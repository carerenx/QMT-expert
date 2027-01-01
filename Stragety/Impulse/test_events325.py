# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_events325.py
import unittest

from events325 import CASH
from events325 import FIRST
from events325 import HALT
from events325 import RESUME
from events325 import stop_view
from prices322 import price


class AnnouncementChecks(unittest.TestCase):
    def setUp(self):
        self.previous = "2026-10-30"
        self.raw = {self.previous: dict(open=9, close=10), RESUME: dict(open=11, close=11, ref=10, dividend=0)}
        self.data = dict(book={HALT: self.raw}, blocked={CASH})

    def test_no_fill_price(self):
        view = stop_view(self.data, [FIRST], False)
        bar = view["book"][HALT][FIRST]
        self.assertEqual(bar, dict(close=10, ref=10, volume=0, amount=0))
        self.assertNotIn(FIRST, self.raw)
        self.assertEqual(price(self.raw, [self.previous, FIRST]), (None, "open"))
        self.assertEqual(price(self.raw, [FIRST, RESUME]), (None, "open"))
        self.assertEqual(price(self.raw, [self.previous, FIRST, RESUME])[1], "interior")

    def test_dividend_case_separate(self):
        self.assertEqual(stop_view(self.data, [FIRST], True)["blocked"], set())
        self.assertEqual(stop_view(self.data, [FIRST], False)["blocked"], {CASH})
        self.assertEqual(self.data["blocked"], {CASH})

    def test_never_replace_traded_or_outside_dates(self):
        for day in [self.previous, RESUME, "2026-11-19"]:
            with self.assertRaises(AssertionError):
                stop_view(self.data, [day], False)
        self.raw[FIRST] = dict(open=9, close=10)
        with self.assertRaises(AssertionError):
            stop_view(self.data, [FIRST], False)
