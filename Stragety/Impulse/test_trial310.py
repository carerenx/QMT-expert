# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_trial310.py
import argparse
from contextlib import redirect_stdout
from io import StringIO
import unittest

import numpy as np

from check_trial310 import contribution
from trial_cash310 import alternatives, compare_boundary, output, parse_funds, risk


class TestCapital(unittest.TestCase):
    def test_decimal_amount(self):
        self.assertEqual(parse_funds("26527.60"), 2652760)
        self.assertEqual(parse_funds("0.01"), 1)
        for bad in ("-1", "0", ".1", "30,000", "5e4", "nan", "inf", "1.001", "90071992547410.00"):
            with self.assertRaises(argparse.ArgumentTypeError):
                parse_funds(bad)

    def test_study_and_custom(self):
        left = alternatives({"min_cents": 2652760}, None)
        self.assertEqual(left[-2:], [("below", 2652759), ("at", 2652760)])
        self.assertEqual(alternatives({}, 2652759), [("input", 2652759)])

    def test_equal_peaks(self):
        for early in (30009.723039999997, 30009.72304):
            first = np.full(241, 30000.)
            first[35] = early
            first[37] = 30009.72304
            first[40] = 29000.
            r = risk(30000, ["20250211"], [first])
            self.assertEqual(r["peak"], "20250211 10:05")
            self.assertEqual(r["trough"], "20250211 10:10")
            self.assertAlmostEqual(r["peak_loss"], 1009.72304)

    def test_peak_starts_at_custom_cash(self):
        r = risk(10000, ["20230103"], [np.full(241, 9500)])
        self.assertAlmostEqual(r["dd"], -5.)
        self.assertEqual(r["peak"], "start")

    def test_no_trade_never_claims_a_market_loss_limit(self):
        r = dict(qualified=1, mode="dip", net=0, ever=0, full=0, first=0, requested=0, missed=60, extra=0,
                 fees=0, pct=0, dd=0, flipped=0, vs_scaled=0, cash=.01, start="20250210")
        sink = StringIO()
        with redirect_stdout(sink):
            output([r]*41, [], 1, False)
        self.assertIn("全组未成交", sink.getvalue())
        self.assertNotIn("最低结清盈亏", sink.getvalue())

    def test_change_is_net_of_one_cent(self):
        left = dict(start="20261105", mode="jump", qualified=1, names="A B C D E", cash=99.99,
                    requested=3, first=3, last=4, net=-2, fees=1, first_spent=50, dd=-5, end="20261110")
        right = dict(left, cash=100, net=5, first_spent=90)
        r = compare_boundary(left, right)
        self.assertEqual((r["change"], r["spent_change"], r["flipped"]), (7, 40, 1))
        with self.assertRaises(AssertionError):
            compare_boundary(left, dict(right, cash=101))

    def test_action_changes_qty_once(self):
        code = "600570"
        first = dict(actions={}, positions={code: 100}, orders={
            "buy": dict(code=code, side=1, deals={"41": [100, 10., 6.]})})
        last = dict(actions={code: [100, 1, 30, "20220819", 8, "20220825"]}, positions={}, orders={
            "sell": dict(code=code, side=-1, deals={"40": [130, 8., 7.]})})
        marks = {code: {"price": np.full((2, 241), 10.)}}
        result = contribution(code, [first, last], marks, 0)
        self.assertEqual((result["shares"][241], result["shares"][242]), (100, 130))
        self.assertAlmostEqual(result["pnl"][-1], 35.)


if __name__ == "__main__":
    unittest.main()
