# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_review296.py。V296.md。合成边界，绝不取行情。
import datetime as dt
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from paper_review296 import check_book, check_time, parse, quotes, review, same, settle


def request():
    return dict(last_bar=40, start=41, code="X", side=1, filled=0, gross=0., fees=0., qty=300, limit=10.,
                deals={}, closed=None, final=None, cancel=False)


def quote(volume=10000):
    return dict(volume=volume, ref=10., close=10., high=10., low=10., amount=volume*10., outside=False)


def funds():
    return dict(pos={}, cash=5000., budget={"X": 4000.})


class IndependentReview(unittest.TestCase):
    def test_partial_at_expiry(self):
        o = request()
        ledger = funds()
        settle(o, quote(), 41, .0005, ledger)
        self.assertTrue(o["cancel"])
        self.assertEqual(o["filled"], 100)
        self.assertIsNone(o["final"])
        for label in range(42, 51):
            settle(o, quote(0), label, .0005, ledger)
            self.assertIsNone(o["closed"])
        settle(o, quote(0), 51, .0005, ledger)
        self.assertEqual(o["final"], 100)
        self.assertEqual(o["closed"], 53)
        self.assertEqual(ledger["pos"], {"X": 100})
        self.assertAlmostEqual(ledger["cash"], 3993.48)
        self.assertAlmostEqual(ledger["budget"]["X"], 2993.48)

    def test_partial_then_full(self):
        o = request()
        ledger = funds()
        for step in range(41, 44):
            settle(o, quote(), step, .0005, ledger)
        self.assertEqual(o["final"], 300)
        self.assertEqual(o["closed"], 45)
        self.assertEqual(len(o["deals"]), 3)
        self.assertAlmostEqual(o["fees"], 9.56)
        self.assertAlmostEqual(ledger["cash"], 1990.44)

    def test_label_gap_and_wrong_time(self):
        with self.assertRaises(ValueError):
            settle(request(), quote(), 42, .0005, funds())
        row = dict.fromkeys(["start", "end", "at"], "2026-12-31T10:10:15")
        row["label"] = "20261231100900"
        check_time("20261231", 41, row)
        row["at"] = "2026-12-31T10:11:00"
        with self.assertRaises(ValueError):
            check_time("20261231", 41, row)

    def test_same_minute_and_late_book(self):
        row = dict(timetag="20261231 10:10:00", status="ok", side=1, ask=1001, bid=1000, base=1001,
                   source="ask", edge=1021, lag=1., limit=1010, margin=11, reference_yuan=10.,
                   minute_volume=10000, volume=100000)
        when = dt.datetime(2026, 12, 31, 10, 10, 1)
        check_book(row, quote(), 1, when)
        late = dict(row, timetag="20261231 10:09:59", status="time", lag=2.)
        late.pop("edge")
        late.pop("margin")
        check_book(late, quote(), 1, when)
        with self.assertRaises(ValueError):
            check_book(dict(late, status="ok"), quote(), 1, when)
        with self.assertRaises(ValueError):
            check_book(dict(row, margin=12), quote(), 1, when)

    def test_untrusted_input(self):
        with self.assertRaises(ValueError):
            parse(b'{"a": 1, "a": 1}')
        with self.assertRaises(ValueError):
            parse(b'{"a": NaN}')
        with self.assertRaises(ValueError):
            same(True, 1, "volume")
        with self.assertRaises(ValueError):
            quotes({"X": dict(quote(), outside=True)}, {"X": 10.})

    def test_read_only_folder(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with self.assertRaises(ValueError):
                review(folder)
            path = folder/"20260116.json"
            path.write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "20260116.json"):
                review(folder)
            self.assertEqual(path.read_bytes(), b"{}")
            self.assertEqual(list(folder.iterdir()), [path])
