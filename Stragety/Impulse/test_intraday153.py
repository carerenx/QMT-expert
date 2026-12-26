# 离线单元测试 python Stragety/Impulse/test_intraday153.py。仅合成分钟序列，见 V153.md。
from types import SimpleNamespace
import unittest
import numpy as np
from intraday_risk_core import drawdown,mark_day


def fill(symbol,t,n):
    return SimpleNamespace(code=symbol,minute=t,detail=t+2,qty=n,price=10.,fee=5.)


class Intraday(unittest.TestCase):
    def setUp(self):
        self.prices = {c:np.full(241,10.) for c in "AB"}
        self.flags = {c:np.ones(241,dtype=bool) for c in "AB"}

    def test_execution_precedes_notification(self):
        self.prices["B"][42] = 9.5
        self.flags["B"][43] = False
        fills = [fill("A",40,-100),fill("B",41,100)]
        end,path = mark_day({"A":150},5000.,25.,self.prices,self.flags,fills)
        self.assertEqual(end,{"A":50,"B":100})
        np.testing.assert_array_equal(path["nav"][39:44],[6525,6520,6515,6465,6515])
        self.assertEqual(path["cash"][41],4990.)
        self.assertEqual(path["overnight"][42],500.)
        self.assertEqual(path["new"][42],950.)
        self.assertEqual(path["no_volume"][43],1000.)

    def test_no_day_trade(self):
        fills = [fill("B",40,100),fill("B",50,-100)]
        with self.assertRaises(AssertionError):
            mark_day({"A":100},5000.,0.,self.prices,self.flags,fills)

    def test_no_volume_fill(self):
        self.flags["A"][40] = False
        with self.assertRaises(AssertionError):
            mark_day({"A":100,"B":100},0.,0.,self.prices,self.flags,[fill("A",40,-100)])

    def test_distinct_low_times(self):
        self.prices["A"][70] = 9.
        self.prices["B"][130] = 9.
        end,path = mark_day({"A":100,"B":100},0.,0.,self.prices,self.flags,[])
        self.assertEqual(path["nav"].min(),1900.)
        self.assertEqual(path["nav"][-1],2000.)

    def test_decline_from_initial_and_recovery(self):
        peak,low,recovered,depth = drawdown(np.array([100.,80.,95.,100.,104.,95.]))
        self.assertEqual((peak,low,recovered),(0,1,3))
        self.assertAlmostEqual(depth,.2)

    def test_unrecovered(self):
        peak,low,recovered,depth = drawdown(np.array([90.,100.,85.,93.]))
        self.assertEqual((peak,low,recovered),(1,2,None))
        self.assertAlmostEqual(depth,.15)


if __name__=="__main__":
    unittest.main()
