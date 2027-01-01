# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_windows313.py
import unittest

from trial_windows313 import elapsed, status


class WindowsTest(unittest.TestCase):
    def test_endpoints(self):
        r = dict(first=2, hold=3, total=7)
        self.assertEqual([status(r, i) for i in range(1, 8)],
                         ["waiting", "holding", "holding", "holding", "exiting", "exiting", "settled"])
        self.assertEqual(status(dict(first="", total=""), 60), "waiting")

    def test_previously_waited_path(self):
        dates = {"A": 0, "B": 12, "C": 15}
        r = dict(names="stocks", mode="jump", first="B", wait=12)
        tape = dict(names="stocks", mode="jump", first="B", wait="12", end="C", days="16")
        self.assertEqual(elapsed("A", dates, r, tape),
                         dict(first=13, hold=3, total=16, exit_days=1, end="C"))
        current = elapsed("B", dates, dict(r, wait=0), tape)
        self.assertEqual(current["total"], 4)

    def test_censored(self):
        self.assertEqual(elapsed("A", {"A": 0}, dict(first=""), None)["total"], "")

    def test_bad_join(self):
        r = dict(first="A", mode="jump", names="q", wait=0)
        for bad in (dict(names="x"), dict(mode="dip"), dict(days="3")):
            tape = dict(dict(names="q", mode="jump", days="4", wait="0", end="B"), **bad)
            with self.assertRaises(AssertionError):
                elapsed("A", {"A": 0, "B": 3}, r, tape)


if __name__ == "__main__":
    unittest.main()
