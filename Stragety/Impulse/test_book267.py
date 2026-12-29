# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_book267.py. No live services. See V267.md."""
import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from check_qmt253 import strategy
from test_qmt253 import Feed


def tick(ask=10.01, bid=10., minute=10):
    return dict(timetag="20261229 10:%02d:01" % minute, askPrice=[ask], bidPrice=[bid],
                askVol=[int(ask > 0)], bidVol=[int(bid > 0)], lastClose=10.,
                lastPrice=10., volume=10000)


class TestBook(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = patch("os.path.expanduser", return_value=self.tmp.name)
        root.start()
        self.addCleanup(root.stop)
        self.q = strategy()
        self.q._log = Mock()
        self.q.get_trade_detail_data = Mock(side_effect=AssertionError("account"))
        self.q.passorder = Mock(side_effect=AssertionError("order"))
        self.q.cancel = Mock(side_effect=AssertionError("cancel"))
        self.feed = Feed()
        self.quote = dict(close=10., ref=10., volume=100000)
        self.end = datetime.datetime(2026, 12, 29, 10, 10, 2)

    def tearDown(self):
        for spy in (self.q.get_trade_detail_data, self.q.passorder, self.q.cancel):
            spy.assert_not_called()

    def cycle(self, minute):
        clock = self.end.replace(minute=minute)
        self.feed.get_full_tick = lambda names: {n: tick(minute=minute) for n in names}
        self.q.observed_at = lambda: clock
        self.q.cycle(self.feed, clock)
        return self.q.load_last(self.feed.day)

    def test_priority_and_empty_sides(self):
        for side in [1, -1]:
            for ask, bid, src in [(10.01, 10., "ask" if side > 0 else "bid"), (0., 10., "bid"),
                                  (10.01, 0., "ask"), (0., 0., "last")]:
                row = self.q.book_row(tick(ask, bid), self.quote, self.end, side)
                self.assertEqual(row["source"], src)
            empty = dict(tick(0., 0.), volume=0, lastPrice=0.)
            row = self.q.book_row(empty, dict(self.quote, volume=0), self.end, side)
            self.assertEqual(row["source"], "ref")
            with self.assertRaises(ValueError):
                self.q.book_row(empty, self.quote, self.end, side)

    def test_subcent_reference_is_not_an_order_book_price(self):
        ref = 31.807692307692307
        data = dict(tick(31.89, 31.88), lastClose=ref, lastPrice=31.88)
        quote = dict(self.quote, close=31.88, ref=ref)
        item = self.q.book_row(data, quote, self.end, -1)
        self.assertEqual(item["base"], 3188)
        self.assertEqual(item["reference_yuan"], ref)
        self.assertTrue(item["subcent_reference"])
        empty = dict(tick(0., 0.), volume=0., lastPrice=0., lastClose=ref)
        with self.assertRaisesRegex(ValueError, "整分"):
            self.q.book_row(empty, dict(quote, volume=0), self.end, -1)

    def test_no_silent_fallback_or_crossed_market(self):
        for data in [dict(tick(), bidPrice=[]), dict(tick(), askVol=[0]),
                     dict(tick(), askPrice=[0, 10.], askVol=[0, 1]), tick(9.99),
                     tick(10.), tick(10.015), dict(tick(), lastPrice=float("nan")), {}]:
            code = "600050"
            book = self.q.book_rows({"600050.SH": data}, {code: self.quote}, self.end, 1)
            self.assertEqual(book[code]["status"], "unknown")
            self.assertNotIn("margin", book[code])
        self.assertEqual(self.q.book_row(tick(10.0100000000001), self.quote, self.end, 1)["ask"], 1001)

    def test_timestamp(self):
        for label in ("20261228 10:10:02", "20261229 10:10:03", "20261229 10:09:59"):
            row = self.q.book_row(dict(tick(), timetag=label), self.quote, self.end, 1)
            self.assertEqual(row["status"], "time")
            self.assertNotIn("margin", row)

    def test_same_tick_no_added_requests(self):
        self.cycle(2)
        start = len(self.feed.reads)

        def bad_one(names):
            rows = {name: tick() for name in names}
            rows["000001.SZ"] = {"lastClose": 10.}
            rows["000063.SZ"] = tick(9.8, 9.79)
            rows["000157.SZ"] = tick(minute=2)
            return rows

        self.feed.get_full_tick = Mock(side_effect=bad_one)
        self.q.observed_at = lambda: self.end
        self.q.cycle(self.feed, self.end)
        first = self.q.load_last(self.feed.day)
        self.feed.get_full_tick.assert_called_once()
        self.assertEqual(len(self.feed.reads) - start, 1)
        book = first["reads"]["1010"]["book"]
        self.assertEqual(book["000001"]["status"], "unknown")
        self.assertEqual(book["000157"]["status"], "time")
        self.assertLess(book["000063"]["margin"], 0)
        self.assertEqual(len(first["preview"]["orders"]), 5)
        last = self.cycle(11)
        self.assertEqual(first["preview"], last["preview"])
        self.assertEqual(book, last["reads"]["1010"]["book"])
        html = self.q.result_page(last)
        self.assertIn("越界 1 · 未核实 2", html)
        self.assertIn("盘口异时", html)
        self.assertIn("10:11 复读对照", html)
        self.assertFalse(last["orders"])

    def with_previous(self):
        old = dict(day=self.feed.dates[-2], run="OBSERVE", left=0, orders={}, positions={}, halt="",
                   targets=["000001", "600050", "601138"])
        self.q.save(old)
        state = self.cycle(2)
        self.assertEqual(state["exit_watch"], ["600050", "601138"])
        return state

    def test_previous_exit_and_restart(self):
        self.with_previous()
        state = self.cycle(9)
        row = state["exit_read"]
        self.assertEqual(row["label"], "20261229100800")
        self.assertEqual([b["source"] for b in row["book"].values()], ["bid", "bid"])
        self.assertEqual(row["book"]["601138"]["limit"], 990)
        n = len(self.feed.reads)
        self.q.init(self.feed)
        self.assertEqual(state, self.cycle(9))
        self.assertEqual(len(self.feed.reads), n)
        self.assertEqual(row, self.cycle(10)["exit_read"])
        file = Path(self.tmp.name)/"Impulse253"/"OBSERVE"/"20261229_result.html"
        self.assertIn("退出观察 · 卖价下界", file.read_text(encoding="utf-8"))

    def test_exit_missed_or_late(self):
        original = self.with_previous()
        self.assertNotIn("exit_read", self.cycle(10))
        self.q.save(original)
        self.q.observed_at = Mock(side_effect=[self.end.replace(minute=9, second=59), self.end])
        self.q.observe_exits(self.feed, original)
        self.assertEqual(original["exit_read"]["status"], "late")
        self.assertNotIn("book", original["exit_read"])

    def test_exit_read_error_not_replaced(self):
        state = self.with_previous()
        self.feed.stale = True
        row = self.cycle(9)["exit_read"]
        self.assertEqual(row["status"], "failed")
        self.feed.stale = False
        self.assertEqual(row, self.cycle(9)["exit_read"])
        self.assertEqual(len(self.cycle(10)["preview"]["orders"]), 5)
        self.q.MODE = "LIVE"
        with self.assertRaisesRegex(ValueError, "仅观察"):
            self.q.observe_exits(self.feed, state)

    def test_empty_day_skips_etf_and_missing_previous(self):
        self.cycle(2)
        self.assertNotIn("exit_read", self.cycle(9))
        self.assertEqual(self.q.book_rows({}, {"510300": self.quote}, self.end, 1), {})
