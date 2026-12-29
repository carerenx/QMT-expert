"""No live connections. Afternoon label, volume and grouping checks."""
from copy import deepcopy
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
import unittest

import pandas as pd

import afternoon257 as take
from check_afternoon257 import afternoon, aggregate, difference, FIELDS, PAIRS
from check_qmt253 import strategy


class TestAfternoon(unittest.TestCase):
    def setUp(self):
        self.q = strategy()
        self.data = dict(date="20261229", prec="10.0", data=[
            "1334 10.0 1000 1000000", "1335 10.01 1198 1198050", "1336 10.01 1280 1280000"])

    def test_adjacent_rows_only(self):
        v = afternoon(self.data, 35, "000001", self.q)
        self.assertEqual(v["volume"], 19800)
        self.assertEqual(v["amount"], Decimal("198050"))
        self.assertEqual(v["capacity"], 100)
        self.assertEqual(v["buy"], Decimal("10.11"))
        self.assertEqual(v["sell"], Decimal("9.91"))
        self.data["data"][-1] = "1336 1 1 1"
        self.assertEqual(v, afternoon(self.data, 35, "000001", self.q))

    def test_same_price_volume_different(self):
        before = afternoon(self.data, 35, "000001", self.q)
        self.data["data"][1] = "1335 10.01 1205 1205000"
        later = afternoon(self.data, 35, "000001", self.q)
        self.assertEqual(difference(before, later), dict(close=0, volume=1, amount=1, capacity=1, buy=0, sell=0))
        later.update(ref=Decimal("9.5"))
        with self.assertRaises(ValueError):
            difference(before, later)

    def test_duplicate_missing_or_reverse(self):
        for lines in [self.data["data"][1:], self.data["data"]*2, self.data["data"][::-1],
                      ["1334 10.0 1000 1000000", "1335 10.01 999 1900000"]]:
            with self.assertRaises(ValueError):
                afternoon(dict(self.data, data=lines), 35, "000001", self.q)

    def test_no_late_request_accepted(self):
        start = take.at(35)
        row = dict(code="510300", start=start.isoformat(), end=(start+timedelta(seconds=2)).isoformat(),
                   url=take.sources("510300")["minute"])
        with patch.object(take, "symbols", return_value=["510300"]):
            take.timings(35, [row])
            row["end"] = (start + timedelta(seconds=27)).isoformat()
            with self.assertRaises(ValueError):
                take.timings(35, [row])

    def test_no_repeated_or_missing_stock(self):
        codes = ["510300", "000001", "000002"]
        rows = [dict(label=1300+l, earlier=1300+a, later=1300+b, code=c, **dict.fromkeys(FIELDS, 0))
                for l, a, b in PAIRS for c in codes[1:]]
        with patch("check_afternoon257.symbols", return_value=codes):
            rows[0]["volume"] = rows[0]["amount"] = 1
            self.assertEqual(aggregate(pd.DataFrame(rows)).changed.sum(), 1)
            for bad in [rows[1:], rows+[deepcopy(rows[0])]]:
                with self.assertRaises(ValueError):
                    aggregate(pd.DataFrame(bad))


if __name__ == "__main__":
    unittest.main()
