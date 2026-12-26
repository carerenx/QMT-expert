# 离线测试 python Stragety/Impulse/test_priority117.py。见 V117.md，使用合成数据。
import unittest
import numpy as np
from priority_core import feasible,rankings,resolve_prefix


class Priority(unittest.TestCase):
    def test_no_skip(self):
        for j in range(7):
            result = resolve_prefix(list(range(7)),lambda i:None if i==j else i!=1)
            if j<6:
                self.assertIsNone(result["targets"])
                self.assertEqual(result["review"],j)
            else:
                self.assertEqual(result["targets"],[0,2,3,4,5])

    def test_short(self):
        self.assertEqual(resolve_prefix([1,2],lambda c:c==2)["targets"],[2])

    def test_prices(self):
        self.assertEqual(feasible([1,2,3,4],{1:2.7,2:3.,3:90.,4:100.}),[2,3])
        for x in [float("nan"),0,-1]:
            with self.assertRaises(ValueError):
                feasible([1],{1:x})

    def test_tied(self):
        a = np.ones((20,7))
        lower = a*1e8
        lower[:,2] = 0
        prior = dict(codes=list(range(7)),close=a,reference=a,turnover=lower,upper=a*1e8)
        for order in rankings(prior).values():
            self.assertEqual(order,list(range(1,7)))

if __name__=="__main__":
    unittest.main()
