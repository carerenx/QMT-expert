# 离线合成检查 python Stragety/Impulse/test_pending135.py。见 V135.md。
import unittest
from types import SimpleNamespace
import numpy as np
from Impulse_v135_pending import variants,buy_cost


class Pending(unittest.TestCase):
    def setUp(self):
        self.x = SimpleNamespace(code="600001",date="2025-01-02",minute=40,side=-1,submit=300,
                                 limit=10.,qty=0,price=0.,fee=0.)
        self.nxt = SimpleNamespace(code="600001",minute=51,side=-1,submit=300,limit=10.)
        self.bars = np.zeros((52,6))
        self.bars[:,:4] = 10.

    def simulate(self,available=300):
        return list(variants(self.x,self.bars,10.,.0005,True,"strict",available,self.nxt))

    def test_terminal_before_detail(self):
        self.bars[50,4:] = [30000,300000]
        result = self.simulate()
        self.assertEqual([v["extra"] for v in result],[0,0,300])
        self.assertTrue(result[-1]["delay"])
        self.assertTrue(result[-1]["stale"])

    def test_remaining_sale_still_fits(self):
        self.bars[41,4:] = [10000,100000]
        result = self.simulate(400)
        self.assertEqual(result[0]["extra"],100)
        self.assertFalse(result[0]["stale"])

    def test_two_minimum_fees(self):
        self.x.side = 1
        self.nxt.side = 1
        self.bars[41,4:] = [20000,200000]
        self.bars[42,4:] = [30000,300000]
        result = self.simulate(buy_cost(3000.,True))
        self.assertEqual(result[-1]["extra"],300)
        self.assertTrue(result[0]["stale"])
        self.assertAlmostEqual(result[-1]["split_excess"],5.)
        self.assertAlmostEqual(result[-1]["lock_excess"],5.)

    def test_cancel_boundary(self):
        self.bars[51,4:] = [30000,300000]
        self.assertEqual(self.simulate()[-1]["extra"],0)

    def test_no_relaxation_of_limit(self):
        self.bars[41,:] = [9.99,9.99,9.99,9.99,30000,299700]
        self.assertEqual(self.simulate()[-1]["extra"],0)


if __name__=="__main__":
    unittest.main()
