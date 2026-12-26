# 离线合成检查 python Stragety/Impulse/test_flat134.py。见 V134.md。
import unittest
from attribute134 import split_effect
from delayed_core import match


class Flat(unittest.TestCase):
    def quantity(self,rule,side,price,limit=None,volume=20000,amount=None):
        if limit is None:
            limit = price
        if amount is None:
            amount = price*volume
        req = ("a","600001",side,300,limit)
        bar = [price,price,price,price,volume,amount]
        return match(req,bar,10.,.0005,True,rule)[0]

    def test_default(self):
        for side in (-1,1):
            for price in (9.,11.):
                self.assertEqual(self.quantity("strict",side,price),0)
            for rule in ("sell","both","strict"):
                self.assertEqual(self.quantity(rule,side,10.4),200)

    def test_sell_only(self):
        self.assertEqual(self.quantity("sell",-1,11.),200)
        self.assertEqual(self.quantity("sell",-1,9.),0)
        self.assertEqual(self.quantity("sell",1,11.),0)
        self.assertEqual(self.quantity("sell",1,9.),0)

    def test_both(self):
        self.assertEqual(self.quantity("both",-1,11.),200)
        self.assertEqual(self.quantity("both",1,9.),200)
        self.assertEqual(self.quantity("both",1,11.),0)
        self.assertEqual(self.quantity("both",-1,9.),0)

    def test_preserve_filters(self):
        self.assertEqual(self.quantity("both",-1,11.,limit=11.01),0)
        self.assertEqual(self.quantity("both",1,9.,limit=8.99),0)
        self.assertEqual(self.quantity("sell",-1,11.,volume=9999),0)
        self.assertEqual(self.quantity("sell",-1,11.,amount=200000),0)
        self.assertEqual(self.quantity("sell",-1,11.,volume=0),0)
        with self.assertRaises(ValueError):
            self.quantity("unknown",-1,11.)

    def test_split_interaction(self):
        values = {frozenset():10.,frozenset("A"):11.,frozenset("B"):8.,frozenset("AB"):13.}
        self.assertEqual(split_effect("AB",values),dict(A=3.,B=0.))


if __name__=="__main__":
    unittest.main()
