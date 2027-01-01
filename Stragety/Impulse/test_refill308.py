# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_refill308.py
import unittest

import numpy as np

from refill_risk308 import BASE, drawdown, intraday, pair, stamp, use_refill


class RefillReview(unittest.TestCase):
    def test_policy(self):
        self.assertTrue(use_refill("fixed", -.1))
        self.assertFalse(use_refill("half", .1))
        self.assertFalse(use_refill("original", 0))
        self.assertFalse(use_refill("original", 1e-12))
        self.assertTrue(use_refill("original", 1e-8))

    def test_timeline(self):
        day = "20260109"
        self.assertEqual([stamp(day, i)[-5:] for i in (0, 41, 120, 121, 240)],
                         ["09:30", "10:11", "11:30", "13:01", "15:00"])

    def test_intraday_dip_recovered_at_close(self):
        bar = np.full(241, BASE, dtype=float)
        bar[42] = 55000.
        bar[82] = 44000.
        result = drawdown(["20260109"], [bar])
        self.assertAlmostEqual(result["dd"], -20.)
        self.assertEqual(result["peak"], "20260109 10:12")
        self.assertEqual(result["trough"], "20260109 10:52")

    def test_early_loss(self):
        bar = np.full(241, BASE, dtype=float)
        bar[20] = 49500.
        bar[21] = 50100.
        result = drawdown(["20260109"], [bar])
        self.assertEqual(result["peak"], "start")
        self.assertAlmostEqual(result["dd"], -1.)

    def test_fill_minute_and_due(self):
        c = "000001"
        prices = np.full((1, 241), 10.)
        prices[0, :41] = 11.
        s = dict(initial=BASE, opening={}, positions={c: 100}, targets=[c], cash=48995., due={"later": 10.},
                 orders={"a": dict(code=c, deals={"41": [100, 10., 5.]}, start=41, side=1, filled=100, final=100)})
        marks = {c: dict(price=prices, traded=np.ones_like(prices, dtype=bool))}
        nav = intraday(s, marks, 0, {"nav": BASE+5})
        self.assertEqual((nav[40], nav[41]), (BASE+10, BASE+5))
        marks[c]["traded"][0, 41] = False
        with self.assertRaises(AssertionError):
            intraday(s, marks, 0, {"nav": BASE+5})

    def test_refill_paired(self):
        half = dict(start="20260109", confirmed=0, recovery=-1, fourth="20260114", cash=50000, fees=100,
                    buy_fourth=0, buy_later=0, dd=-4., pct=0.)
        fixed = dict(half, cash=49000, fees=150, buy_fourth=20000, dd=-7., pct=-2.)
        r = pair(dict(half=half, original=half, fixed=fixed))
        self.assertEqual((r["vs_fixed"], r["deeper"]), (1000, 3.))
        with self.assertRaises(AssertionError):
            pair(dict(half=half, original=fixed, fixed=fixed))


if __name__ == "__main__":
    unittest.main()
