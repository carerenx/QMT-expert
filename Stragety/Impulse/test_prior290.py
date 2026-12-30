# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_prior290.py。见V290.md。
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from prior_clock290 import read_prices, review, starting_states
from test_clock289 import fixture


class Prior(unittest.TestCase):
    def setUp(self):
        self.first = fixture()[-1]
        self.dates = self.first["dates"]
        self.history = self.first["prior"]["510300"]
        self.prices = [[d, 10., 10.] for d in self.dates[-11:]]

    def states(self, source="ten"):
        return starting_states(self.dates, self.history, source, self.prices)

    def test_elapsed(self):
        self.assertEqual(self.states(), {0})
        for j in range(11):
            self.prices[j][1:] = [9.5, 9.5]
            self.assertEqual(self.states(), {0, j+1})
            self.prices[j][1:] = [10.4, 10.4]
            self.assertEqual(self.states(), {0, max(0, j-8)})
            self.prices[j][1:] = [10., 10.]

    def test_daily_bounds(self):
        self.prices[-1][1:] = [9.5, 10.4]
        self.assertEqual(self.states("daily"), {0, 2, 11})
        self.prices[-1][1:] = [9.5, 9.6]
        with self.assertRaisesRegex(ValueError, "收盘"):
            self.states("daily")

    def test_boundary_is_inclusive(self):
        self.prices[-1][1:] = [9.6, 10.25]
        self.assertEqual(self.states("daily"), {0, 2, 11})

    def test_dip_has_priority(self):
        self.history[14][0] = 9.1
        self.prices[-1][1:] = [10.4, 10.4]
        self.assertIn(11, self.states())
        self.assertNotIn(2, self.states())

    def test_shifted_date(self):
        self.prices[1][0] = self.prices[0][0]
        with self.assertRaisesRegex(ValueError, "日期"):
            self.states()

    def test_bad_price_file(self):
        header = "day,code,ten\n"
        valid = [d+",510300,10.0\n" for d in self.dates[-11:]]
        for records in [valid[:-1], valid+valid[-1:], ["20240102,000001,10\n"]+valid[1:],
                        ["20240102,510300,nan\n"]+valid[1:], ["20240102,510300,-1\n"]+valid[1:]]:
            with self.subTest(records=records), self.assertRaises(ValueError):
                read_prices((header+"".join(records)).encode())

    def test_end_to_end(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            ledger = folder/(self.first["day"]+".json")
            ledger.write_text(json.dumps(self.first), encoding="utf8")
            prices = folder/"prices.csv"
            prices.write_text("day,code,ten\n"+"".join(d+",510300,10\n" for d in self.dates[-11:]), encoding="utf-8-sig")
            result = review(prices, folder)
            self.assertEqual(result["initial"], [0])
            self.assertTrue(result["latest"]["common_if_verified"])
            self.assertIsNone(result["first_without_history"])
            self.assertEqual(result["first_if_verified"], self.first["day"])
            self.assertEqual(json.loads(ledger.read_text(encoding="utf8")), self.first)


if __name__ == "__main__":
    unittest.main()
