# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_drill276.py. Mock quotes only. See V276.md."""
from copy import deepcopy
from datetime import datetime
from pathlib import Path
import unittest
from unittest.mock import Mock

from test_depth273 import five
import test_qmt253


class TestDrill(unittest.TestCase):
    def setUp(self):
        self.env = test_qmt253.TestNative()
        self.addCleanup(self.env.doCleanups)
        self.env.setUp()
        self.q = self.env.q
        self.feed = self.env.c
        self.skip = set()
        self.clock = 2
        self.revise = False
        self.shift = set()
        self.book = True
        self.original = self.feed.get_market_data_ex
        self.feed.get_market_data_ex = self.bars
        self.feed.get_full_tick = Mock(side_effect=self.ticks)

    def tearDown(self):
        for spy in (self.q.passorder, self.q.cancel, self.q.get_trade_detail_data):
            spy.assert_not_called()

    def bars(self, *args, **options):
        data = self.original(*args, **options)
        for code, frame in data.items():
            if "low" not in frame:
                continue
            if code == "510300.SH":
                for field in ("low", "high", "close"):
                    frame[field] = 10.
                frame["amount"] = 1000000.
            if self.clock == 2 and code[:6] in self.skip:
                frame["volume"] = 0
                frame["amount"] = 0.
            if self.clock == 11 and self.revise:
                frame["volume"] = 100
                frame["amount"] = 100000.
        return data

    def ticks(self, names):
        result = {}
        for code in names:
            tick = five(self.clock) if self.book else {}
            tick["lastClose"] = 9.99 if code[:6] in self.shift else 10.
            if self.clock == 11 and self.revise:
                tick["askVol"] = [2, 2, 7, 20, 100]
            result[code] = tick
        return result

    def step(self, minute):
        self.clock = minute
        self.env.tick(10, minute)
        state = self.q.load_last(self.feed.day)
        self.assertIsNone(state["preview"])
        self.assertIsNone(state["budget"])
        self.assertEqual(state["last"], 39)
        for name in ("orders", "exhausted", "targets", "positions"):
            self.assertFalse(state[name])
        return state

    def test_tail_completion_keeps_requested_panel_and_state(self):
        self.skip = set(self.q.STOCKS[:6])
        self.step(2)
        self.feed.get_full_tick.reset_mock()
        original = self.step(10)["reads"]["1010"]
        self.assertEqual(original["codes"], [self.q.ETF]+self.q.STOCKS[:11])
        code = self.q.STOCKS[10]
        for mode, qty in [("dip", 400), ("jump", 900)]:
            trial = original["drills"][mode]
            self.assertEqual(trial["names"], self.q.STOCKS[6:11])
            self.assertEqual(trial["rows"][code]["qty"], qty)
            self.assertNotIn("orders", trial)
        self.q.init(self.feed)
        self.step(10)
        self.feed.get_full_tick.assert_called_once()
        self.revise = True
        state = self.step(11)
        self.assertEqual(self.feed.get_full_tick.call_count, 2)
        self.assertEqual(state["reads"]["1010"], original)
        other = state["reads"]["1011"]
        self.assertNotIn("drills", other)
        self.assertEqual(other["quotes"][code]["volume"], 10000)
        terms = original["drills"]["dip"]["rows"][code]
        self.assertIn("需第2档", self.q.drill_label(original, other, code, terms))
        page = Path(self.env.tmp.name)/"Impulse253"/"OBSERVE"/"20261229_result.html"
        html = page.read_text(encoding="utf8")
        self.assertIn("未触发日演练 · 无交易信号", html)
        self.assertIn("假设急涨", html)
        self.assertIn("假设急跌", html)

    def test_missed_first_and_legacy_never_backfill(self):
        self.step(2)
        state = self.step(11)
        self.assertNotIn("1010", state["reads"])
        self.assertNotIn("drills", state["reads"]["1011"])
        self.assertEqual(self.q.drill_panel(state), "")
        state["reads"]["1010"] = state["reads"]["1011"]
        self.assertEqual(self.q.drill_panel(state), "")

    def test_first_late_has_no_drill(self):
        state = self.step(2)
        self.clock = 10
        self.q.observed_at = Mock(side_effect=[datetime(2026, 12, 29, 10, 10, 59), datetime(2026, 12, 29, 10, 11)])
        self.q.read_minute(self.feed, state, 41)
        self.assertEqual(state["reads"]["1010"]["status"], "late")
        self.assertNotIn("drills", state["reads"]["1010"])
        self.assertEqual(self.q.drill_panel(self.step(11)), "")

    def test_reference_change_keeps_conditions_distinct(self):
        self.step(2)
        self.shift.add(self.q.STOCKS[0])
        state = self.step(10)
        self.assertEqual(state["reads"]["1010"]["status"], "ok")
        self.assertIn("首读前收变化", self.q.drill_panel(state))
        self.assertNotIn("rows", state["reads"]["1010"]["drills"]["dip"])

    def test_second_reference_change_and_missing_book(self):
        self.step(2)
        self.book = False
        first = self.step(10)
        self.assertIn("未核实", self.q.drill_panel(first))
        self.shift.add(self.q.ETF)
        self.assertIn("基金前收变化", self.q.drill_panel(self.step(11)))

    def test_failures_and_zero_causes(self):
        state = self.step(2)
        names = self.q.STOCKS[:5]
        points = deepcopy(state["snapshot"])
        before = deepcopy(state)
        run = self.q.cash_drill
        self.assertEqual(run(state, "dip", names[:-1], points)["status"], "short")
        self.assertEqual(run(state, "dip", names, {})["status"], "missing")
        points[names[0]]["outside"] = True
        self.assertEqual(run(state, "dip", names, points)["status"], "outside")
        self.assertEqual(state, before)
        for code in names:
            points[code].update(close=80., ref=80., outside=False)
            state["snapshot"][code].update(close=80., ref=80.)
        points[names[0]]["volume"] = 0
        dip = run(state, "dip", names, points)["rows"]
        self.assertEqual(dip[names[0]]["shortfall"], "容量、预算")
        self.assertEqual(dip[names[1]]["shortfall"], "预算")
        self.assertEqual(run(state, "jump", names, points)["rows"][names[0]]["shortfall"], "容量")

    def test_triggered_and_live_excluded(self):
        state = self.step(2)
        with self.assertRaises(ValueError):
            self.q.cash_drill(dict(state, mode="dip"), "dip", self.q.STOCKS[:5], {})
        self.q.MODE = "LIVE"
        with self.assertRaises(ValueError):
            self.q.cash_drill(state, "jump", self.q.STOCKS[:5], {})
