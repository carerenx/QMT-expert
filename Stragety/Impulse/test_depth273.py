# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_depth273.py. See V273.md."""
import datetime
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from check_qmt253 import strategy
from test_book267 import tick
from test_qmt253 import Feed


def five(minute=10):
    return dict(tick(minute=minute), askPrice=[10.01, 10.02, 10.03, 10.10, 10.11],
                askVol=[1, 2, 97, 200, 100], bidPrice=[10., 9.99, 9.98, 9.9, 9.89],
                bidVol=[2, 1, 97, 100, 800])


class TestDepth(unittest.TestCase):
    def setUp(self):
        self.q = strategy()
        self.end = datetime.datetime(2026, 12, 29, 10, 10, 2)
        self.quote = dict(close=10., ref=10., volume=100000)
        self.code = "600050"

    def row(self, data, side=1, quote=None, minute=10):
        stock = self.q.symbol(self.code)
        return self.q.book_rows({stock: data}, {self.code: quote or self.quote},
                                self.end.replace(minute=minute), side)[self.code]

    def test_exact_boundary_and_sides(self):
        for side, total in [(1, 300), (-1, 200)]:
            row = self.row(five(), side)
            result = self.q.depth_check(row, row, 300)
            self.assertEqual(result["total"], total)
            self.assertEqual(result["lots"], 2)
            self.assertEqual(result["shares"], 4 if side > 0 else 0)
            self.assertEqual(self.q.depth_label(result, "shares"), "需第4档" if side > 0 else "五档不足")
            self.assertEqual(self.q.depth_check(row, row, 100)["lots"], 1)
            self.assertEqual(self.q.depth_check(row, row, 30100)["lots"], 0)

    def test_bad_depth_keeps_price(self):
        for data in [tick(), dict(five(), askVol=[1, 0, 2, 3, 4]),
                     dict(five(), askPrice=[10.01, 10.03, 10.03, 10.04, 10.05]),
                     dict(five(), askPrice=[10.01, 0, 10.03, 10.04, 10.05], askVol=[1, 0, 1, 1, 1]),
                     dict(five(), askVol=[1, True, 3, 4, 5]), dict(five(), askVol=[1, .5, 3, 4, 5]),
                     dict(five(), askVol=[1, float("nan"), 1, 1, 1])]:
            row = self.row(data)
            self.assertEqual(row["status"], "ok")
            self.assertIn("depth_error", row)
            self.assertIsNone(self.q.depth_check(row, row, 100))

    def test_time_day_side_reference_and_legacy(self):
        good = self.row(five())
        legacy = self.q.book_row(tick(), self.quote, self.end, 1)
        for row in [self.row(five(9)), self.row(five(), -1), legacy,
                    dict(good, reference_yuan=9.), dict(good, timetag="20261228 10:10:02"), {}]:
            self.assertIsNone(self.q.depth_check(row, good, 100))
            self.assertIsNone(self.q.depth_check(good, row, 100))

    def test_no_coverage(self):
        for data, close, qty, status in [(five(), 10., 0, "zero"), (five(), 10.2, 100, "outside"),
                                         (dict(five(), askPrice=[0]*5, askVol=[0]*5), 10., 100, "empty"),
                                         (five(), 9.9, 100, "unreachable")]:
            row = self.row(data, quote=dict(self.quote, close=close))
            out = self.q.depth_check(row, row, qty)
            self.assertEqual(out["status"], status)
            self.assertEqual(out["lots"] + out["shares"], 0)
        row = self.row(dict(five(), askPrice=[10.01, 0, 0, 0, 0], askVol=[1, 0, 0, 0, 0]))
        self.assertEqual(self.q.depth_check(row, row, 100)["lots"], 1)

    def test_fixed_limit_after_revision(self):
        first = self.row(five())
        second = self.row(five(11), quote=dict(self.quote, close=9.9, volume=2000), minute=11)
        self.assertEqual(self.q.depth_check(second, second, 300)["status"], "unreachable")
        result = self.q.depth_check(second, first, 300)
        self.assertEqual(result["limit"], 1010)
        self.assertEqual(result["margin"], second["edge"]-1010)
        self.assertEqual(result["lots"], 2)
        lower = self.row(dict(five(11), askPrice=[9.81, 9.82, 9.83, 9.84, 9.85],
                              bidPrice=[9.8, 9.79, 9.78, 9.77, 9.76]), quote=dict(self.quote, close=9.8), minute=11)
        self.assertEqual(self.q.depth_check(lower, first, 300)["status"], "outside")
        a = dict(status="ok", book={self.code: first})
        b = dict(status="ok", book={self.code: second})
        self.assertIn("10.10</td><td>1000", self.q.depth_panel(b, a))
        self.assertIn("零股", self.q.depth_panel(b, a, dict(orders=[])))
        for earlier in [None, {}, dict(a, status="late"), dict(a, status="failed")]:
            html = self.q.book_summary(dict(reads={"1010": earlier, "1011": b}))
            self.assertIn("五档或对照条件未核实", html)

    def test_observe_reuse_no_accounts(self):
        q = self.q
        q._log = Mock()
        spies = []
        for name in ("passorder", "cancel", "get_trade_detail_data"):
            spies.append(Mock(side_effect=AssertionError(name)))
            setattr(q, name, spies[-1])
        feed = Feed()
        with TemporaryDirectory() as tmp, patch("os.path.expanduser", return_value=tmp):
            for minute in (2, 10, 11):
                clock = self.end.replace(minute=minute)
                q.observed_at = Mock(return_value=clock)
                feed.get_full_tick = Mock(side_effect=lambda names: {n: five(minute) for n in names})
                q.cycle(feed, clock)
                feed.get_full_tick.assert_called_once()
                state = q.load_last(feed.day)
                if minute == 10:
                    initial = state["preview"]
            self.assertEqual(state["preview"], initial)
            self.assertEqual(len(initial["orders"]), 5)
            self.assertFalse(state["orders"])
            html = q.result_page(state)
            self.assertIn("固定首读限价和股数 · 空仓试算", html)
            self.assertIn("若为股", html)
            self.assertIn("需第", html)
            self.assertNotIn("五档或对照条件未核实", html)
            for spy in spies:
                spy.assert_not_called()
