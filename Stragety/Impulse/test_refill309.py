# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_refill309.py
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from paper_clock289 import ETF
from refill_review309 import allocation, boundary, fourth, recovery, render, review, third


def sample():
    return dict(day="20251126", dates=["20251124", "20251125"], anchor=4.559,
                prior={ETF: [[4.557, 4.564], [4.597, 4.557]]}, snapshot={ETF: dict(ref=4.597)},
                targets=["000001"], positions={"000001": 100}, cash=20000.)


def final():
    return dict(day="20251127", dates=["20251126"], prior={ETF: [[4.626, 4.597]]},
                targets=["000001"], opening={"000001": 100}, positions={"000001": 100},
                confirmed=True, refill=True, initial=20000., cash=20000., orders={})


class TestRefill(unittest.TestCase):
    def test_equality(self):
        r = third(sample(), True)
        self.assertEqual(r["below"], 4.559)
        self.assertEqual(r["above"], 4.560)
        self.assertNotIn("fourth", r)
        self.assertLessEqual(recovery(r["terms"], 4.559), 1e-12)

    def test_adjusted_reference(self):
        terms = dict(anchor=4., close1=4.1, ref2=4.1, close2=4., ref3=3.9)
        self.assertEqual(boundary(terms), dict(below=3.9, above=3.901))
        self.assertAlmostEqual(recovery(terms, 3.9), 0.)

    def test_different_reference_rejected(self):
        s = final()
        s["prior"][ETF][-1][1] = 4.598
        with self.assertRaisesRegex(ValueError, "参考价"):
            fourth(third(sample(), True), s)

    def test_confirmation_without_fills(self):
        record = fourth(third(sample(), True), final())
        self.assertTrue(record["refill"])
        self.assertEqual(record["increased"], 0)
        self.assertEqual(record["new"], 0)

    def test_old_inventory(self):
        s = final()
        s["opening"]["000002"] = 100
        s["refill"] = False
        r = fourth(third(sample(), True), s)
        self.assertTrue(r["confirmed"])
        self.assertEqual(r["old"], ["000002"])
        self.assertFalse(r["refill"])

    def test_partial_with_later_order(self):
        s = final()
        first = dict(code="000001", side=1, start=41, qty=200, filled=100, gross=1000., fees=6.)
        later = dict(first, start=53, qty=100, gross=1010.)
        s["orders"] = {"one": first, "two": later}
        s["positions"]["000001"] = 300
        row = allocation(s, "000001")
        self.assertEqual((row["first"], row["fills"], row["debit"]), (200, 200, 2022.))

    def test_unqualified_not_upgraded(self):
        text = render(dict(last="20251126", checked=3, note="演练", reports=[third(sample(), False)]))
        self.assertIn("计时未确认", text)
        self.assertIn("未确认第3日收盘", text)

    def test_missing_and_bad_folder(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            with self.assertRaisesRegex(ValueError, "没有已完成"):
                review(folder)
            (folder/"20250103.json").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "20250103"):
                review(folder)


if __name__ == "__main__":
    unittest.main()
