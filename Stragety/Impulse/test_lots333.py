# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_lots333.py
# V333.md。合成金额核对原分配、预留交界、成交容量及异常资料。
from fractions import Fraction
from pathlib import Path
import tempfile
import unittest

from lots333 import Lots, cents, money, read_input


def example(prices, volume=500000):
    return {str(i): (p, volume) for i, p in enumerate(prices)}


def independent(lots, cash):
    left = Fraction(cash, lots.scale)
    size = len(lots.prices)
    quantities = {}
    for c in sorted(lots.floor, key=lots.floor.get, reverse=True):
        if lots.switch is not None and lots.switch <= cash:
            slot = max(Fraction(lots.floor[c]), left/size)
            left -= slot
            size -= 1
        else:
            slot = left/5
        room = min(Fraction(cash, 4), slot)
        n = 0
        while n < lots.caps[c] and lots.debit(c, n+1) <= room*10000:
            n += 1
        quantities[c] = n*100
    return quantities


class Intervals(unittest.TestCase):
    def test_exact(self):
        data = example([315, 488, 488, 1842, 5754])
        for mode in ("dip", "jump"):
            for condition in ("base", "joint"):
                lots = Lots(mode, data, condition)
                for cash in range(0, 6300000, 26179):
                    low, high, expected = lots.interval(cash)
                    self.assertEqual(expected, independent(lots, cash))
                    self.assertEqual(expected, independent(lots, low))
                    if low:
                        self.assertNotEqual(expected, independent(lots, low-1))
                    if high is not None:
                        self.assertEqual(expected, independent(lots, high))
                        self.assertNotEqual(expected, independent(lots, high+1))

    def test_drop(self):
        lots = Lots("dip", example([500, 550, 600, 650, 8000]), "base")
        a = lots.interval(lots.switch-1)
        b = lots.interval(lots.switch)
        self.assertGreater(a[2]["0"], b[2]["0"])
        self.assertEqual(a[1], lots.switch-1)
        self.assertEqual(b[0], lots.switch)

    def test_merge(self):
        lots = Lots("dip", example([2500]*5, 10000), "base")
        low, high, qty = lots.interval(lots.switch)
        self.assertLess(low, lots.switch)
        self.assertIsNone(high)
        self.assertEqual(set(qty.values()), {100})

    def test_volume(self):
        p = example([500]*5, 19999)
        p["0"] = (500, 0)
        self.assertEqual(Lots("dip", p, "joint").interval(10000000)[:2], (0, None))
        lots = Lots("dip", p, "base")
        self.assertIsNone(lots.switch)
        self.assertEqual(lots.interval(10000000)[2], {"0": 0, "1": 100, "2": 100, "3": 100, "4": 100})

    def test_float_boundary(self):
        cases = [
            ([2801, 655, 5053, 4427, 1662], "base", 4922467, "1", 1500),
            ([2801, 655, 5053, 4427, 1662], "joint", 3288253, "1", 1000),
            ([2055, 1454, 1655, 3181, 1611], "base", 5147809, "0", 500),
            ([5259, 4493, 3280, 5274, 1525], "base", 3057136, "4", 400),
        ]
        for prices, policy, amount, code, qty in cases:
            lots = Lots("jump", example(prices), policy)
            self.assertEqual(lots.differences([amount-1, amount, amount+1]), [(amount, code, qty, qty-100)])
            self.assertEqual(lots.interval(amount)[2][code], qty)
            self.assertEqual(lots.interval(amount-1)[2][code], qty-100)

    def test_format(self):
        for item in ("NaN", "2.001", "-3", "0.0e2"):
            with self.assertRaises(ValueError):
                cents(item)
        self.assertEqual(money(cents("30.5")), "30.50")

    def test_bad_quotes(self):
        header = "day,time,mode,code,limit,volume\n"
        rows = "".join("20261119,10:09,dip,00000{},30.1,10000\n".format(i) for i in range(5))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"sample.csv"
            for value in (rows.replace("10:09", "10:10", 1), rows.replace("000001", "000000"),
                          rows.replace("10000", "100.5"), rows.replace("20261119", "20261118", 1)):
                path.write_text(header+value, encoding="utf8")
                with self.assertRaises(ValueError):
                    read_input(path)
