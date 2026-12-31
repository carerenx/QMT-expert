# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_prices294.py。仅离线，见V294.md。
from types import SimpleNamespace
from unittest import TestCase

import pandas as pd

from Impulse_v294_prices import EVENTS, signal_only, verify_targets
from trace_impact294 import by_date, changed_lots, leg, reconcile


class PriceReplay(TestCase):
    def setUp(self):
        self.market = SimpleNamespace(codes=["600588", "600703"],
                                      days=pd.DatetimeIndex(["2025-04-07", "2026-03-24"]))

    @staticmethod
    def read(market, i):
        return {key: dict(codes=market.codes, close=[13.46, 13.44], volume=[7, 9]) for key in ("minute", "five")}

    def test_only_one_input(self):
        seen = []
        changed = signal_only(self.read, ("A",), seen)
        result = changed(self.market, 0)
        for field in ("minute", "five"):
            self.assertEqual(result[field]["close"], [13.43, 13.44])
            self.assertEqual(result[field]["volume"], [7, 9])
        self.assertEqual(self.read(self.market, 0)["minute"]["close"][0], 13.46)
        self.assertEqual(changed(self.market, 1), self.read(self.market, 1))
        self.assertEqual(seen, ["2025-04-07"])
        with self.assertRaises(AssertionError):
            changed(self.market, 0)

    def test_revised_input(self):
        def revised(market, i):
            q = self.read(market, i)
            q["five"]["close"][1] = 13.43
            return q

        with self.assertRaises(AssertionError):
            signal_only(revised, ("B",), [])(self.market, 1)

    def test_extra_target_rejected(self):
        event = EVENTS["A"]
        days = pd.date_range(event[0], periods=13).strftime("%Y-%m-%d")
        base = pd.DataFrame(dict(day=days, left=list(range(11, -1, -1))+[0], picks=event[4],
                                 mode="dip", exposure=1., decide=0, positive=0))
        log = base.copy()
        log.loc[:11, "picks"] = event[5]
        self.assertEqual(verify_targets(log, base, ("A",)), 12)
        log.loc[12, "picks"] = event[5]
        with self.assertRaises(AssertionError):
            verify_targets(log, base, ("A",))

    def test_incomplete_exit(self):
        trades = pd.DataFrame([["d1", "X", 300, 10., 5.], ["d2", "X", -200, 11., 5.]],
                              columns=["date", "code", "qty", "price", "fee"])
        with self.assertRaises(AssertionError):
            leg(dict(fills=trades), "d1", "d2", "X")
        trades.loc[1, "qty"] = -300
        self.assertAlmostEqual(leg(dict(fills=trades), "d1", "d2", "X")["net"], 290.)

    def test_later_income(self):
        def book(qty):
            daily = pd.DataFrame(index=["d0", "d1", "d2", "d3"])
            fills = pd.DataFrame([["d1", "X", qty], ["d3", "X", -qty]], columns=["date", "code", "qty"])
            return dict(daily=daily, fills=fills)

        books = dict(base=book(200), A=book(100))
        market = SimpleNamespace(days=books["base"]["daily"].index, codes=["X"],
                                 div={(1, 0): .10, (2, 0): .05, (3, 0): 0.},
                                 split={(1, 0): 1., (2, 0): 1., (3, 0): 1.})
        row = dict(before="base", after="A", common_flat="d0", trades_post_flat=2, later_delta=-5.)
        details = [dict(day="d1", flow_delta=100.), dict(day="d3", flow_delta=-100.)]
        reconcile(market, row, books, details)
        self.assertEqual(row["later_income"], -5.)
        row["later_delta"] = 0.
        with self.assertRaises(AssertionError):
            reconcile(market, row, books, details)

    def test_equal_quantities_different_fills(self):
        def book(entries):
            trades = pd.DataFrame(entries, columns=["date", "code", "qty", "price", "fee"])
            log = pd.DataFrame(dict(picks=["", "X"]), index=["d1", "d2"])
            return dict(log=log, daily=log, fills=trades, trades=by_date(trades))

        old = book([["d2", "X", 200, 10., 5.]])
        new = book([["d2", "X", 100, 10., 5.]]*2)
        rows = list(changed_lots("strict", "base", "A", dict(base=old, A=new), "d1"))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["difference"], 0)
        self.assertEqual(rows[0]["flow_delta"], -5.)
