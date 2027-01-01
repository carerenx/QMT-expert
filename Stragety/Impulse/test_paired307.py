# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_paired307.py
from collections import Counter
from types import SimpleNamespace
import unittest

import numpy as np

from check_paired307 import combine, mapping, stats, valuation
from paired_pool307 import confirm, fund, listing, purchase, ring


def material():
    bars = np.zeros((13, 115, 1, 6))
    bars[:, :, 0] = [10., 10., 10., 10., 100000., 1000000.]
    return SimpleNamespace(bars=bars, split=np.ones((13, 1)), div=np.zeros((13, 1)),
                           close=np.full((13, 1), 10.), reference=np.full((13, 1), 10.),
                           sell_tax=np.full(13, .0005))


class TestPaired(unittest.TestCase):
    def test_equal_weight_inclusion(self):
        names = ["%06d" % i for i in range(83)]
        original = ring(names, "20250101", 0)
        self.assertTrue(all(len(set(b)) == 5 for b in original))
        self.assertEqual(Counter(c for b in original for c in b), dict.fromkeys(names, 5))
        self.assertEqual(original, ring(list(reversed(names)), "20250101", 0))
        self.assertNotEqual(original, ring(names, "20250101", 1))

    def test_split_and_lock(self):
        day = "2022-04-29"
        days = [day, "2022-05-05"]
        self.assertEqual(listing("603288", day, 1.1, 200, days), (days[-1], 20))
        with self.assertRaises(AssertionError):
            listing("603288", day, 1.1, 201, days)
        self.assertEqual(listing("603501", "2022-07-28", 1.35, 100, ["2022-07-29"]), ("2022-07-29", 35))

    def test_entry_day_dividend_excluded(self):
        m = material()
        m.div[0, 0] = .5
        m.div[3, 0] = .2
        m.split[3, 0] = 1.1
        m.bars[3, 40, 0, 4:] = 0
        value = valuation(m, 0, 3, 0, False, False)
        self.assertAlmostEqual(value[0], 12.)
        self.assertEqual(value[1:], (1, 0))

    def test_fourth_day_only_uses_prior(self):
        m = material()
        m.bars[12, 40, 0, 3] = 12.
        m.bars[3, 41, 0, 3] = 8.
        m.close[3:, 0] = 12.
        self.assertFalse(confirm(m, 3))
        self.assertAlmostEqual(fund(m, 0, 12, True), 10.)
        m.close[2, 0] = 10.1
        self.assertTrue(confirm(m, 3))
        self.assertAlmostEqual(fund(m, 0, 12, True), 35.)
        self.assertAlmostEqual(valuation(m, 0, 12, 0, True, True)[0], 35.)

    def test_incomplete_pool_and_no_imputation(self):
        day = "20240101"
        names = [str(i) for i in range(10)]
        plan = dict(start=day, mode="dip", ranking=" ".join(names), eligible=10, etf=0.)
        def row(group, i, basket):
            return dict(start=day, group=group, slot=str(i), names=" ".join(basket), mode="dip", profit=50, pct=.1)
        ok = [row("top", 0, names[:5])]
        missing = [row("next", 0, names[5:])]
        for rep in (0, 1):
            for i, basket in enumerate(ring(names, day, rep)):
                target = missing if (i, rep) == (1, 0) else ok
                target.append(row("ring"+str(rep), i, basket))
        vectors = []
        r = combine(plan, mapping(ok), mapping(missing), vectors)
        self.assertIsNone(r["pool"])
        self.assertIsNone(r["next"])
        self.assertEqual(r["percentile"], 0)
        self.assertEqual((r["n_0"], r["n_1"]), (9, 10))
        self.assertAlmostEqual(r["available"], .1)
        self.assertEqual(vectors[2]["pct"].split()[1], "NA")

    def test_trim_by_gap(self):
        data = [dict(start=str(i), a=x, b=y) for i, (x, y) in
                enumerate([(100, 101), (1, 0), (2, 0), (3, 0), (100, None)])]
        result = stats(data, "all", "dip", "total", "a", "b")[0]
        self.assertEqual((result["n"], result["wins"], result["trim3"]), (4, 3, -1))

    def test_bad_notional_stops_request(self):
        m = material()
        m.bars[0, 39, 0, 5] = 990000
        names = ["1", "2", "3", "4", "5"]
        state = dict(day="20240101", targets=names, opening={}, exposure=.5, refill=False)
        account = dict(cash=50000, pos={}, orders={}, exhausted=[], budget=None)
        with self.assertRaisesRegex(ValueError, "申请用量额不符"):
            purchase(m, 0, dict.fromkeys(names, 0), state, account)


if __name__ == "__main__":
    unittest.main()
