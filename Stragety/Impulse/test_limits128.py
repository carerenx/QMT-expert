# 离线测试 python Stragety/Impulse/test_limits128.py。合成行情，见 V128.md。
from types import SimpleNamespace
import unittest
import numpy as np
import pandas as pd
from Impulse_v128_limits import evaluate
from lot_core import reserve,independent


class Limits(unittest.TestCase):
    def setUp(self):
        m = SimpleNamespace(pool="A")
        m.days = pd.to_datetime(["2021-01-04","2021-01-05"])
        m.codes = ["510300"]+[f"60000{i}" for i in range(5)]
        m.reference = np.full((2,6),10.)
        m.close = m.reference.copy()
        m.sell_tax = np.full(2,.001)
        m.div = np.zeros((2,6))
        m.split = np.ones((2,6))
        m.bars = np.full((2,80,6,6),10.)
        m.bars[:,:,:,4] = 100000
        m.bars[:,:,:,5] = 1000000
        self.m = m
        self.plan = np.array([[-1]*5,[1,2,3,4,5]])

    def price(self,value):
        self.m.reference[1,1] = value
        self.m.close[1,1] = value
        self.m.bars[1,:,1,:4] = value
        self.m.bars[1,:,1,5] = value*100000

    def case(self,policy):
        return evaluate(self.m,self.plan,"2021-01-05",True,policy)[0]

    def test_cap(self):
        self.price(80.)
        self.assertEqual(self.case("reserve")["coverage"],1)
        self.assertEqual(self.case("cap")["coverage"],.8)

    def test_buffer(self):
        self.price(70.)
        self.m.bars[1,41,1,1] = 71.
        self.m.bars[1,45,1,3] = 70.8
        self.assertEqual(self.case("reserve")["recovered"],0)
        self.assertEqual(self.case("both")["recovered"],1)

    def test_rounding(self):
        rng = np.random.default_rng(128)
        for i in range(300):
            names = list(range(i%5+1))
            ref = rng.uniform(3,90,5)
            bars = np.ones((5,6))
            bars[:,3] = ref*rng.uniform(.92,1.08,5)
            args = (names,6000,bars,ref,bool(i%2),.02)
            a = reserve(*args)
            b = independent(*args)
            for j in names:
                self.assertAlmostEqual(a[j],b[j])


if __name__=="__main__":
    unittest.main()
