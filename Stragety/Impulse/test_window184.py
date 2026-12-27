# 离线合成核验 python Stragety/Impulse/test_window184.py。无实盘入口，见V184.md。
from decimal import Decimal
import unittest
from window_volume_core import disturb,measure


class Window(unittest.TestCase):
    def setUp(self):
        self.raw = [(4*i,Decimal(4000*i)) for i in range(6)]
        self.bar = dict(volume="2000",low="9.99",high="10.01")

    def test_boundary(self):
        for v,ok in ((1900,True),(2100,True),(1899,False),(2101,False)):
            self.assertEqual(measure(self.raw,dict(self.bar,volume=v))["new_ok"],ok)

    def test_double(self):
        info = measure(disturb(self.raw,"double"),self.bar)
        self.assertTrue(info["old_ok"])
        self.assertFalse(info["new_ok"])
        self.assertEqual(info["gap"],400)
        self.assertEqual(measure(self.raw,self.bar)["gap"],0)

    def test_shift(self):
        info = measure(disturb(self.raw,"shift"),self.bar)
        self.assertTrue(info["new_ok"])
        self.assertFalse(info["old_ok"])
        self.assertEqual(info["one"],0)

    def test_freeze(self):
        info = measure(disturb(self.raw,"freeze"),self.bar)
        self.assertFalse(info["old_ok"] or info["new_ok"])
        self.assertEqual(info["gap"],-400)

    def test_reversal(self):
        with self.assertRaises(ValueError):
            measure(self.raw[::-1],self.bar)


if __name__=="__main__":
    unittest.main()
