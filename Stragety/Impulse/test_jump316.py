# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_jump316.py
from copy import deepcopy
import unittest

from one_jump316 import classify, compare


def day(n):
    return dict(day="2026030"+str(n), cash=100., initial=100., opening={}, left=0, event="", orders={}, clear=True)


class SingleJumpTests(unittest.TestCase):
    def setUp(self):
        self.a = [day(k) for k in range(1, 7)]
        for i in range(1, 4):
            self.a[i].update(left=3-i, clear=False)
        self.b = deepcopy(self.a)
        self.a[1]["event"] = "jump"
        self.b[1]["event"] = "skip"
        self.a[4]["cash"] = 110.
        self.b[4]["cash"] = 101.
        self.a[5].update(cash=90., orders={"order": dict(qty=100, side=1)})
        self.b[5]["cash"] = 92.

    def test_direction(self):
        result = compare(self.a, self.b, 1, True)
        self.assertEqual(result, compare(self.b, self.a, 1, False))
        self.assertEqual(result["clear"], "20260305")
        self.assertEqual(result["at_clear"], 9.)
        self.assertEqual(result["final_delta"], -2.)
        self.assertEqual(result["later"], -11.)
        self.assertEqual(result["sign_flip"], 1)
        self.assertEqual(result["first_diff"], "20260306")

    def test_wait_for_both(self):
        self.a[4]["clear"] = False
        row = compare(self.a, self.b, 1, True)
        self.assertEqual(row["clear"], "20260306")
        self.assertEqual(row["size_days"], 0)
        self.assertEqual(row["sign_flip"], 0)

    def test_inconsistent(self):
        for i, key, value in [(0,"cash",90), (1,"event",""), (2,"left",0), (3,"event","dip"), (5,"clear",False)]:
            wrong = deepcopy(self.a)
            wrong[i][key] = value
            with self.assertRaises(AssertionError):
                compare(wrong, self.b, 1, True)

    def test_separate_events(self):
        rows = {d: dict(qualified=str(int(d == "c"))) for d in "abc"}
        self.assertEqual([classify(d, {"a"}, rows) for d in rows], ["roll", "uncertain", "confirmed"])


if __name__ == "__main__":
    unittest.main()
