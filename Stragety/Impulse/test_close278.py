# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_close278.py. Local fixtures."""
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import check_close278 as audit


class TestClose278(unittest.TestCase):
    def test_gap_versus_prices(self):
        self.assertEqual(audit.pair_change(10, 10, 9, 9)["outcome"], "different")
        both = audit.pair_change(10, 11, 9, 10)
        self.assertTrue(both["sina_changed"])
        self.assertFalse(both["gap_changed"])
        self.assertTrue(audit.pair_change(10, 8, 9, 9)["direction_changed"])
        self.assertEqual(audit.pair_change(10, 10, 9, 10)["outcome"], "resolved")
        self.assertEqual(audit.pair_change(10, 10, 10, 9)["outcome"], "new")
        self.assertEqual(audit.pair_change(10, 10, 10, 10)["outcome"], "equal")

    def test_empty_stays_unknown_even_if_close_exists(self):
        data = audit.pair_change(10, 10, None, 10)
        self.assertEqual(data["outcome"], "missing")
        self.assertTrue(all(value is None for key, value in data.items() if key != "outcome"))

    def test_duplicate_or_unavailable(self):
        row = dict(day="2026-12-30 10:00:00", volume="51", close="10.05")
        self.assertEqual(audit.five_price([row]), Decimal("10.05"))
        for bars in [[], [row, row], [dict(row, volume="0")], [dict(row, close="NaN")]]:
            with self.assertRaises(ValueError):
                audit.five_price(bars)

    def test_same_price_different_capacity(self):
        a = dict(label="1009", close=Decimal("11"), reference=Decimal("11"), volume=9900,
                 turnover=108900, cumulative_volume=100000, cumulative_amount=1100000)
        b = dict(a, volume=10000, turnover=110000)
        row = audit.revisions("002456", a, b)
        self.assertTrue(row["volume"] and row["lots"] and row["turnover"])
        self.assertFalse(row["buy"] or row["sell"] or row["close"])
        self.assertNotIn("lots", audit.revisions("510300", a, b))
        with self.assertRaisesRegex(ValueError, "different minute"):
            audit.revisions("002456", a, dict(b, label="1010"))

    def test_seal_preserves_original_file(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"plan.json"
            audit.save_once(path, b"first")
            audit.save_once(path, b"first")
            with self.assertRaisesRegex(ValueError, "sealed"):
                audit.save_once(path, b"later")
            self.assertEqual(path.read_bytes(), b"first")
