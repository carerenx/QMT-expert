# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_prices293.py。见V293.md。
from itertools import product
import unittest
from unittest.mock import patch

from price_interval293 import band, cut_points, evaluate, exact, fund_mode, fund_result, grid, price_ok, ranking
from review_prices293 import case31


def quote(ref=10., price=10., low=9.99, high=10.01, volume=1):
    return dict(ref=ref, price=price, low=low, high=high, volume=volume)


class Prices(unittest.TestCase):
    def test_quoted_grid(self):
        self.assertEqual(grid(4.8149999999999995, 1000), 4815)
        with self.assertRaises(AssertionError):
            grid(4.8145, 1000)
        with self.assertRaises(AssertionError):
            grid(10.001, 100)

    def test_strict_prices(self):
        self.assertEqual(band(10), (908, 1092))
        self.assertEqual(band(3)[0], 301)
        self.assertEqual(band(90)[1], 8999)
        self.assertFalse(price_ok(907, 10.))
        self.assertFalse(price_ok(1093, 10.))
        self.assertTrue(price_ok(908, 10.))
        self.assertTrue(price_ok(1092, 10.))
        self.assertEqual(band(93.35), (8467, 8999))

    def test_neither_endpoint_passes(self):
        for ref, lo, hi in ((2.9, 3., 3.20), (93.35, 84.66, 90.)):
            result = evaluate({"A": quote(ref, lo, lo, hi)})
            self.assertFalse(result["fixed"]["A"])
            self.assertTrue(result["possible"]["A"])
            self.assertIsNotNone(result["changes"]["A"]["in_range"])

    def test_all_price_combinations(self):
        codes = list("ABCDEFGH")
        samples = [quote() for _ in codes]
        samples[0] = quote(price=9.08, low=9.07, high=9.09)
        samples[1] = quote(3., 3., 2.99, 3.01)
        samples[-1] = quote(90., 90., 89.99, 90.01)
        combined = evaluate(dict(zip(codes, samples)))
        info = ranking(codes, combined)
        self.assertEqual([x["code"] for x in info["movable"]], ["A", "B"])
        variations = set()
        for a, b, z in product(range(907, 910), range(299, 302), range(8999, 9002)):
            trial = [a, b]+[1000]*5+[z]
            keep = tuple(c for c, t, s in zip(codes, trial, samples) if price_ok(t, s["ref"]))[:5]
            variations.add(keep)
        self.assertEqual(len(variations), 4)
        self.assertTrue(all("H" not in entry for entry in variations))

    def test_zero_volume_cannot_become_eligible_by_price(self):
        quotes = {c: quote() for c in "ABCDEFG"}
        quotes["A"] = quote(volume=0)
        result = ranking(list(quotes), evaluate(quotes))
        self.assertEqual(result["names"], list("BCDEF"))
        self.assertEqual(result["movable"], [])

    def test_reference_and_bounds(self):
        with self.assertRaises(AssertionError):
            evaluate({"A": quote(price=9.97)})
        self.assertFalse(evaluate({"A": quote(112., 112., 111., 113.)})["possible"]["A"])

    def test_etf_tick_priority(self):
        cut = cut_points(4., [[4., 4., 1.]]*20)
        self.assertEqual(fund_mode(3840, cut), "cash")
        self.assertEqual(fund_mode(4100, cut), "cash")
        self.assertEqual(fund_result(3.840, 3.839, 3.851, cut)["fund_flip"], 3839)
        self.assertEqual(fund_result(4.100, 4.1, 4.101, cut)["fund_flip"], 4101)
        inverted = (exact(4.2), exact(4.1))
        self.assertEqual(fund_mode(4199, inverted), "dip")
        self.assertEqual(fund_result(4.199, 4.19, 4.21, inverted)["fund_alt"], "jump")

    def test_nearer_price_outside_range(self):
        r = evaluate({"A": quote(10., 10.01, 9., 10.1)})["changes"]["A"]
        self.assertEqual(r["nearest"], 1093)
        self.assertEqual(r["in_range"], 907)

    def test_pending_day_cannot_be_accepted(self):
        with patch("capture279.inputs", return_value=({}, {})), patch("capture279.replay") as replay:
            for status in ("unclaimed", "late", "failed", "invalid"):
                replay.return_value = ({}, {"status": {"morning": status}})
                with self.assertRaisesRegex(ValueError, "尚未通过"):
                    case31()


if __name__ == "__main__":
    unittest.main()
