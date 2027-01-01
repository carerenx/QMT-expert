# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_stress314.py
from copy import deepcopy
import unittest

from check_stress314 import examine
from stress_round314 import PLAN, cap, constrained, process


P = {p.name: p for p in PLAN}


def run_order(case, buy=True, lost=False):
    day = "20260105"
    bars = [[10., 10.01, 9.99, 10., 10000., 100000.] for _ in range(115)]
    bars[39][4:] = [60000., 600000.]
    side = 1 if buy else -1
    order = dict(code="000001", start=41, side=side, qty=200, limit=10.1 if buy else 9.9,
                 filled=0, fees=0., gross=0., lost=lost, last=40, deals={}, closed=None)
    a = dict(cash=10000., budget={"000001": 4000.}, free={"000001": 200}, pos={} if buy else {"000001": 200})
    quote = dict(low=9.99, high=10.01, close=10., volume=10000., ref=10., outside=False)
    for t in range(41, 52):
        process(order, quote, t, .0005, a, P[case])
        if order["closed"]:
            break
    examine(order, case, bars, 10., day, lost)
    return order, bars, a


class StressTests(unittest.TestCase):
    def test_split_commission(self):
        o = run_order("minimum")[0]
        self.assertEqual(len(o["deals"]), 2)
        self.assertAlmostEqual(o["fees"], 10+2002*.00152)

    def test_sale(self):
        outcome = run_order("impact", False)
        self.assertAlmostEqual(outcome[0]["fees"], 5+1998*.00302)
        self.assertFalse(outcome[2]["pos"])
        self.assertEqual(outcome[2]["free"]["000001"], 0)

    def test_capacity(self):
        o = run_order("half")[0]
        self.assertEqual(o["closed"], 53)
        self.assertEqual(o["filled"], 0)
        self.assertEqual(cap({"volume": 10000}, 50, P["half"]), 50)
        self.assertEqual(cap({"volume": 10000}, 100, P["half"]), 0)

    def test_loss_and_delay(self):
        self.assertEqual(run_order("lost", lost=True)[0]["filled"], 0)
        self.assertEqual(run_order("lost")[0]["filled"], 200)
        self.assertEqual(list(run_order("delay")[0]["deals"]), ["42", "43"])

    def test_adverse(self):
        q = dict(close=10.99, ref=10., low=10.98, high=11.)
        self.assertFalse(constrained(q, 1, P["base"]))
        self.assertTrue(constrained(q, 1, P["limit"]))
        self.assertFalse(constrained(q, -1, P["limit"]))
        q.update(close=9.01, low=9., high=9.02)
        self.assertTrue(constrained(q, -1, P["joint"]))
        self.assertFalse(constrained(q, 1, P["joint"]))
        q.update(close=10., high=10., low=10.)
        self.assertTrue(constrained(q, -1, P["limit"]))

    def test_audit_catches_disagreement(self):
        output = run_order("base")
        for key, val in (("qty", 700), ("closed", 41), ("limit", 10.11), ("fees", 0)):
            o = deepcopy(output[0])
            o[key] = val
            with self.assertRaises(AssertionError):
                examine(o, "base", output[1], 10., "20260105", False)
        wrong = deepcopy(output[0])
        wrong["deals"]["41"][2] += .01
        with self.assertRaises(AssertionError):
            examine(wrong, "base", output[1], 10., "20260105", False)


if __name__ == "__main__":
    unittest.main()
