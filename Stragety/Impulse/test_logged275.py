# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_logged275.py. Fakes only. See V275.md."""
from copy import deepcopy
from datetime import timedelta
from unittest.mock import Mock
import unittest

from check_logged275 import verify_record
from test_depth273 import five
import test_route268


class TestLogged(unittest.TestCase):
    def setUp(self):
        self.desk = test_route268.TestRecord()
        self.addCleanup(self.desk.doCleanups)
        self.desk.setUp()
        self.q = self.desk.q
        self.clock = self.desk.clock
        self.code = "600570"

    def note(self, tick, qty, side=1, close=10., late=False):
        data = dict(close=close, volume=100000, ref=10.)
        order = dict(code=self.code, side=side, qty=qty, limit=self.q.limit_price(data, side))
        before = dict(order)
        end = self.clock + timedelta(minutes=int(late))
        self.q.note_prices([order], {self.q.symbol(self.code): tick}, {self.code: data},
                           "20261229", 41, self.clock, end)
        self.assertEqual(before, {k: order[k] for k in before})
        self.q.passorder.assert_not_called()
        return order

    def test_serialized_before_mock_and_five_levels(self):
        feed = self.desk.c
        feed.get_full_tick = Mock(side_effect=lambda names: {n: five() for n in names})
        seen = []
        def submitted(*args):
            order = self.desk.read()["orders"][args[-2]]
            self.assertEqual(order["qty"], args[6])
            self.assertEqual(order["filled"], 0)
            note = verify_record(order, five())
            self.assertEqual(note["if_shares"], "五档不足")
            seen.append(order["key"])
        self.q.passorder.side_effect = submitted
        self.desk.run_batch()
        self.assertEqual(len(set(seen)), 5)
        feed.get_full_tick.assert_called_once()

    def test_odd_sell_and_new_quantity(self):
        tick = five()
        tick["bidVol"] = [60, 40, 100, 200, 500]
        first = self.note(tick, 60, -1)
        saved = deepcopy(first)
        second = self.note(tick, 300, -1)
        self.assertEqual(verify_record(first, tick)["shares"], 1)
        self.assertEqual(verify_record(second, tick)["shares"], 4)
        tick["bidVol"][0] = 0
        self.assertEqual(first, saved)

    def test_unverified_depth_cannot_erase_price(self):
        for tick in [dict(five(), askVol=[1, 2, 0, 4, 5]), dict(five(), askPrice=[10.01], askVol=[1])]:
            order = self.note(tick, 200)
            self.assertEqual(order["price_check"]["status"], "ok")
            self.assertEqual(order["depth_check"]["status"], "unknown")
            self.assertNotIn("lots", order["depth_check"])

    def test_missing_or_late_never_invents_depth(self):
        for tick, late, expected in [(five(9), False, "time"), (five(), True, "late"), ({}, False, "unknown")]:
            order = self.note(tick, 100, late=late)
            self.assertEqual(order["price_check"]["status"], expected)
            self.assertNotIn("depth_check", order)

    def test_empty_unreachable_and_outside(self):
        for price, tick, expected in [(9.9, five(), "unreachable"), (10.2, five(), "outside"),
                                      (10., dict(five(), askPrice=[0]*5, askVol=[0]*5), "empty")]:
            order = self.note(tick, 100, close=price)
            detail = verify_record(order, tick)
            self.assertEqual(detail["status"], expected)
            self.assertEqual(detail["lots"] + detail["shares"], 0)

    def test_submission_failure_retains_one_attempt_only(self):
        self.desk.c.get_full_tick.side_effect = lambda names: {n: five() for n in names}
        self.q.passorder.side_effect = RuntimeError("mock failure")
        with self.assertRaisesRegex(RuntimeError, "mock failure"):
            self.q.cycle(self.desk.c, self.clock)
        book = self.desk.read()
        self.assertTrue(book["halt"])
        self.assertEqual(len(book["orders"]), 1)
        verify_record(next(iter(book["orders"].values())), five())
        self.q.init(self.desk.c)
        self.q.cycle(self.desk.c, self.clock + timedelta(minutes=1))
        self.q.passorder.assert_called_once()
        self.assertEqual(self.desk.read()["orders"], book["orders"])
