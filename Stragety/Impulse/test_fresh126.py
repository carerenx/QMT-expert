# 离线测试 python Stragety/Impulse/test_fresh126.py。合成行情，见 V126.md。
from types import SimpleNamespace
import unittest
import numpy as np
import pandas as pd
from Impulse_v126_fresh import fresh,lot_cost


class Fresh(unittest.TestCase):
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

    def run_case(self,cash):
        return fresh(self.m,1,[1,2,3,4,5],cash,True)

    def test_budget(self):
        cost = 5*lot_cost(10.,10.,True)
        self.assertEqual(self.run_case(cost-.01)["unaffordable"],5)
        self.assertEqual(self.run_case(cost+.01)["filled"],5)

    def test_volume(self):
        self.m.bars[1,:,1,4] = 0
        self.m.bars[1,:,2,4] = 500
        r = self.run_case(10000)
        self.assertEqual(r["no_quote"],1)
        self.assertEqual(r["other"],1)
        self.assertEqual(r["filled"],3)

    def test_idle_budget(self):
        self.m.reference[1,1] = 40
        self.m.bars[1,:,1,:4] = 40
        r = self.run_case(10000)
        self.assertLess(r["pooled_cost"],10000)
        self.assertGreater(r["cost_floor"],10000)
        self.assertEqual(r["unaffordable"],1)


if __name__=="__main__":
    unittest.main()
