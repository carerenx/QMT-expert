# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_continuous315.py
import unittest

from continuous315 import PLAN, propose, schedule
from check_stress314 import examine


class ClockTests(unittest.TestCase):
    def test_synthetic_overlap_can_change_dip_date(self):
        jump = ("jump", ["j"])
        dip = ("dip", ["d"])
        wait = schedule({}, jump, "wait")
        self.assertEqual(wait["left"], 2)
        self.assertTrue(wait["blocked"])
        for k in (1, 0):
            wait = schedule(wait, dip, "wait")
            self.assertEqual(wait["left"], k)
            self.assertFalse(wait["targets"])
        self.assertEqual(schedule(wait, dip, "wait")["event"], "dip")
        free = schedule({}, jump, "dip")
        self.assertEqual(schedule(free, dip, "dip")["event"], "dip")

    def test_held_dip_ignores_jump(self):
        for arm in ("both", "wait", "dip"):
            s = schedule({}, ("dip", ["d"]), arm)
            for left in reversed(range(11)):
                s = schedule(s, ("jump", ["j"]), arm)
                self.assertEqual(s["targets"], ["d"])
                self.assertEqual(s["left"], left)
                self.assertFalse(s["event"])
            self.assertEqual(schedule(s, ("jump", ["j"]), arm)["targets"], ["j"] if arm == "both" else [])

    def setUp(self):
        self.names = list("abcde")
        self.q = {c: dict(close=10., ref=10., volume=500000, outside=False) for c in "abcdef"}
        self.s = dict(day="20260306", targets=self.names, mode="jump", exposure=1., refill=False)
        self.a = dict(budget=None, orders={}, pos={}, cash=50000., free={}, exhausted=[])

    def step(self, minute):
        propose(self.s, self.a, self.q, minute, 60, set(self.names), PLAN[0])

    def test_unfinished_sale_does_not_reopen_budget(self):
        self.a.update(pos={"f": 100}, free={"f": 100})
        self.step(60)
        self.a["pos"].clear()
        self.step(61)
        self.assertFalse(self.a["orders"])
        self.assertIsNone(self.a["budget"])

    def test_handoff(self):
        self.a.update(pos={"f": 100}, free={"f": 100})
        self.step(59)
        self.assertEqual(len(self.a["orders"]), 1)
        self.assertEqual(next(iter(self.a["orders"].values()))["side"], -1)
        self.a["pos"].clear()
        self.step(60)
        self.assertIsNone(self.a["budget"])

    def test_delayed_budget(self):
        self.step(59)
        self.assertFalse(self.a["orders"])
        self.step(60)
        self.assertEqual(len(self.a["orders"]), 5)
        self.assertTrue(all(o["side"] == 1 for o in self.a["orders"].values()))

    def test_review_late_buys_only_on_switch(self):
        order = dict(code="a", side=1, qty=100, start=79, last=79, filled=100, final=100, closed=81,
                     gross=1000., fees=6.52, lost=False, limit=10.10, deals={"79": [100, 10., 6.52]})
        args = (order, "base", [[10., 10., 10., 10., 10000., 100000.]]*115, 10., "20260709", True)
        with self.assertRaises(AssertionError):
            examine(*args)
        self.assertEqual(examine(*args, buy_at=60)[2], 100)


if __name__ == "__main__":
    unittest.main()
