# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_cent304.py。V304.md。仅检查本机模拟算术。"""
import unittest
from decimal import Decimal
from itertools import permutations

from check_native302 import model
from first_lot_core import allocate, native, requirements
from paper_review296 import allocation
from review_native302 import cent_reserves


def quotes(values):
    return {c: dict(ref=r, close=p, volume=1000000) for c, r, p in values}


class Cents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.q = model()

    def setUp(self):
        self.data = quotes([("600703", 16.65, 16.79), ("600392", 24.47, 23.74), ("000960", 36., 35.14),
                            ("600522", 44.86, 44.79), ("000725", 7.63, 7.88)])

    def compare(self, cash, opening=None, exposure=.5, refill=False):
        held = opening or {}
        state = dict(positions=held, opening=held, targets=list(self.data), exposure=exposure, refill=refill)
        account = dict(cash=cash, pos=held)
        names = set(self.data) if refill else set(self.data)-set(held)
        slots = self.q.allocate(state, self.data, cash)
        reconstructed = allocation(state, account, self.data, names, cent_reserves)
        self.assertEqual(slots, reconstructed)
        return slots

    def test_july(self):
        spec = requirements("dip", self.data)
        self.assertEqual(spec["total"], 2652760)
        for cash in (2652759, 2652760, 2652761):
            exact = allocate(spec, cash)
            simulated = native(self.q, "20260709", "dip", self.data, cash)
            self.assertEqual(simulated[0], exact)
            self.assertEqual(self.compare(cash/100), simulated[1])
        self.assertEqual(cent_reserves(self.data, list(self.data))[1], 13263.80)

    def test_november(self):
        self.data = quotes([("002456", 15.51, 16.75), ("600536", 55.44, 58.17), ("603019", 77.7, 79.96),
                            ("600760", 50.8, 50.), ("002709", 23.07, 24.32)])
        self.assertEqual(requirements("dip", self.data)["total"], 4734268)
        self.assertEqual(set(native(self.q, "20241121", "dip", self.data, 4734268)[0].values()), {100})
        self.compare(47342.68)

    def test_subcent_does_not_round_cash_up(self):
        for cash in (26527.599, 26527.599999):
            slots = self.compare(cash)
            self.assertEqual(set(slots.values()), {cash/10})
        self.assertEqual(len(set(self.compare(26527.60).values())), 5)

    def test_permutations(self):
        target = self.compare(26527.60)
        for keys in permutations(self.data):
            self.data = {c:self.data[c] for c in keys}
            self.assertEqual(self.compare(26527.60), target)

    def test_zero_volume(self):
        self.data["600703"]["volume"] = 0
        self.assertEqual(len(set(self.compare(26527.60).values())), 1)
        self.assertFalse(native(self.q, "20260709", "dip", self.data, 2652760)[0]["600703"])

    def test_subcent_cost(self):
        spec = requirements("dip", self.data)
        self.assertTrue(any(t["lot"] != t["lot"].quantize(Decimal("0.01")) for t in spec["terms"].values()))
        expected = {c: float(t["floor"]) for c, t in spec["terms"].items()}
        self.assertEqual(cent_reserves(self.data, set(self.data))[0], expected)

    def test_equal_prices_and_carry(self):
        self.compare(31000., {"600703": 100})
        self.compare(31000., {"600703": 100}, 1., True)
        for quote in self.data.values():
            quote.update(close=20., ref=20.)
        self.assertEqual(len(set(self.compare(25000.).values())), 1)

    def test_true_shortage_remains(self):
        data = quotes([("002466", 56.08, 51.60), ("002709", 39.91, 38.67), ("002460", 64.14, 59.27),
                       ("601138", 60.67, 56.08), ("002812", 55.70, 53.10)])
        self.assertEqual(requirements("dip", data)["total"], 5343524)
        positions = native(self.q, "20251124", "dip", data, 5000000)[0]
        self.assertEqual({k:v for k,v in positions.items() if v}, {"002709":100})
