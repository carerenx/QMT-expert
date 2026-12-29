"""python -m unittest discover -s Stragety/Impulse -p test_close264.py. Local synthetic tests."""
from fractions import Fraction
from pathlib import Path
import tempfile
import unittest

from check_close264 import day_values, threshold, verify_manifest
from close_chain import clock_grid


def example():
    rows = [[t, "10", str(i+1), str((i+1)*1000)] for i, t in enumerate(clock_grid())]
    daily = ["2026-12-29", "10", "10", "10", "10", "241"]
    cross = dict(open="10", close="10", high="10", low="10", volume="24100")
    return rows, daily, cross


class TestClose(unittest.TestCase):
    def test_grid_and_no_forward_fill(self):
        data = example()
        self.assertEqual(day_values(*data), (10., 241000., 0.))
        data[0].pop(64)
        with self.assertRaisesRegex(ValueError, "grid"):
            day_values(*data)

    def test_counters(self):
        data = example()
        data[0][12][2] = "4"
        with self.assertRaisesRegex(ValueError, "counter"):
            day_values(*data)

    def test_volume_tolerance_and_mismatch(self):
        data = example()
        data[2]["volume"] = "24200"
        self.assertEqual(day_values(*data)[2], 100.)
        data[2]["volume"] = "24201"
        with self.assertRaisesRegex(ValueError, "volume"):
            day_values(*data)
        data[2]["volume"] = "24100"
        data[2]["close"] = "10.01"
        with self.assertRaisesRegex(ValueError, "prices"):
            day_values(*data)

    def test_unresolved_action(self):
        data = example()
        data[1].append("action")
        with self.assertRaisesRegex(ValueError, "action"):
            day_values(*data)

    def test_integral_and_fractional_threshold(self):
        direct = threshold([Fraction("3.910"), Fraction("4.060")], Fraction("4"))
        self.assertEqual((direct["dip_max"], direct["jump_min"]), (3.909, 4.061))
        actual = threshold([Fraction("3.90816"), Fraction("4.07745")], Fraction("3.988"))
        self.assertEqual((actual["dip_max"], actual["jump_min"]), (3.908, 4.078))
        self.assertEqual((actual["dip_ratio"], actual["jump_ratio"]), ("24426/24925", "81549/79760"))

    def test_rewritten_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            for name in ("archive.json", "requests.jsonl", "seal.txt"):
                (path/name).write_text("changed", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "capture changed"):
                verify_manifest(path)
