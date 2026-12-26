# 离线测试 python Stragety/Impulse/test_cap118.py。合成行情，见 V118.md。
import unittest
from types import SimpleNamespace
import pandas as pd
import numpy as np
from Impulse_v118_cap import schedules


class Cap(unittest.TestCase):
    def market(self):
        m = SimpleNamespace()
        m.codes = ["510300"]+[f"600{i:03}" for i in range(15)]
        m.days = pd.bdate_range("2021-01-01",periods=36)
        m.reference = np.full((36,16),10.)
        m.close = m.reference.copy()
        m.amount = pd.DataFrame(np.full((36,16),1e8))
        m.bars = np.full((36,31,16,6),10.)
        m.bars[21,30,0,3] = 9.5
        return m

    def test_no_pick(self):
        m = self.market()
        m.bars[21,30,1:11,4] = 0
        m.bars[22,30,0,3] = 10.4
        plan = schedules(m)
        self.assertEqual(list(plan[10][21]),[-1]*5)
        self.assertEqual(list(plan[10][22]),[1,2,3,4,5])
        self.assertEqual(list(plan[10][25]),[-1]*5)
        self.assertEqual(list(plan[0][32]),[11,12,13,14,15])
        self.assertEqual(list(plan[0][33]),[-1]*5)

    def test_partial(self):
        m = self.market()
        m.bars[21,30,1:4,3] = 9.
        plan = schedules(m)
        self.assertEqual(list(plan[5][32]),[4,5,-1,-1,-1])
        self.assertEqual(list(plan[10][32]),[4,5,6,7,8])
        np.testing.assert_array_equal(plan[10],plan[0])

    def test_later_prices(self):
        m = self.market()
        before = schedules(m)
        m.close[21:] = 10.1
        m.bars[22:,30,:,3] = 9.5
        after = schedules(m)
        for k in before:
            np.testing.assert_array_equal(before[k][:33],after[k][:33])


if __name__=="__main__":
    unittest.main()
