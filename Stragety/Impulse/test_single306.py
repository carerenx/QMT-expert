# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_single306.py
import unittest
from types import SimpleNamespace

from check_single306 import stats
from single_exit306 import BASE, account_by_code, liquidate, morning, result, worst


C = "000001"


class Bars:
    def __init__(self, thin=False, flat=False):
        self.thin = thin
        self.flat = flat

    def __getitem__(self, indices):
        label = indices[1]
        if self.thin or label < 38:
            return [10., 0., 0., 10., 0., 0.]
        if self.flat:
            return [11., 11., 11., 11., 20000, 220000]
        return [10., 10.01, 9.99, 10., 20000, 200000]


class TestSingle(unittest.TestCase):
    def run_case(self, bars, count=100, locks=None):
        days = ["20260105", "20260106", "20260107"]
        m = SimpleNamespace(bars=bars, reference={(1, 0): 10.}, close={(0, 0): 10.},
                            sell_tax=[.0005, .0005], split={(1, 0): 1}, div={(1, 0): 0})
        old = dict(day=days[0], cash=1000., positions={C: count}, due={days[1]: 5., days[2]: 1.},
                   locks=locks or {}, left=0, done=True)
        prepared = morning(m, 1, {C: 0}, days, [], old)
        return liquidate(m, 1, {C: 0}, *prepared)

    def test_cash_credit_and_full_exit(self):
        r = self.run_case(Bars())
        self.assertEqual(r["initial"], 1005.)
        self.assertEqual(r["due"], {"20260107": 1.})
        self.assertFalse(r["positions"])
        order = next(iter(r["orders"].values()))
        self.assertEqual((order["side"], order["filled"], order["last_bar"]), (-1, 100, 40))
        self.assertAlmostEqual(r["cash"], 1005+999-5-999*.00202)

    def test_lock_odd_lot(self):
        r = self.run_case(Bars(), 260, {C: ["20260107", 60]})
        self.assertEqual(r["positions"], {C: 60})
        self.assertEqual(r["free"][C], 0)
        self.assertFalse(self.run_case(Bars(), 60)["positions"])

    def test_two_types_of_delay(self):
        thin = self.run_case(Bars(thin=True))
        self.assertFalse(thin["orders"])
        flat = self.run_case(Bars(flat=True))
        self.assertEqual(len(flat["orders"]), 5)
        self.assertEqual(flat["positions"], thin["positions"])
        self.assertTrue(all(o["filled"] == 0 and o["closed"] == o["start"]+12 for o in flat["orders"].values()))

    def test_stock_attribution(self):
        r = dict(start="20260105", mode="jump", qualified=1, profit=93, fees=10, dividends=3)
        first = dict(targets=[C], actions={}, orders={
            "a": dict(code=C, side=1, gross=1000, filled=100, fees=5)})
        last = dict(targets=[], actions={C: [100, 8, 30, "20260109", 3, "20260114"]}, orders={
            "b": dict(code=C, side=-1, gross=1100, filled=130, fees=5)})
        item = account_by_code([first, last], r)[0]
        self.assertEqual((item["net"], item["added"], item["sold"]), (93, 30, 130))
        last["orders"]["b"]["filled"] = 100
        with self.assertRaises(AssertionError):
            account_by_code([first, last], r)

    def test_drawdown(self):
        self.assertAlmostEqual(worst([{"nav": BASE*.9}]), -.1)
        self.assertAlmostEqual(worst([{"nav": BASE*1.2}, {"nav": BASE*.9}]), -.25)

    def test_extremes_and_flips(self):
        sample = [dict(start=str(i), pct=k, profit=k*500, cash=BASE+k*500,
                       at_expiry=BASE-k, fees=1, exit_fees=1, change=k*501,
                       close_dd=0, total_days=4, flat_extra="0", clear_extra="0")
                  for i, k in enumerate([-3, 1, 2, 20])]
        x = stats("all", "both", "total", sample)
        self.assertEqual((x["without_top1"], x["without_top3"]), (0, -3))
        self.assertEqual((x["up_to_down"], x["down_to_up"]), (1, 3))
        self.assertEqual(stats("all", "both", "year", sample[:1])["without_top1"], "")

    def test_incomplete_not_marked_as_cash(self):
        path = [dict(day="a", nav=BASE), dict(day="b", stocks=0, due=1, nav=BASE)]
        with self.assertRaises(AssertionError):
            result(dict(expected="b", period_end="a"), path, 1)


if __name__ == "__main__":
    unittest.main()
