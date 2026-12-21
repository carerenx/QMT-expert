# 离线检查 python Stragety/Impulse/test_resolve105.py。合成数据，见 V105.md。
from datetime import date,timedelta
import unittest
import numpy as np
from observation_core import VERSION
from liquidity_core import resolve


class Resolve(unittest.TestCase):
    def setUp(self):
        self.days = [(date(2021,1,1)+timedelta(days=i)).isoformat() for i in range(21)]
        self.codes = ["510300"]+[f"60000{i}" for i in range(6)]
        self.state = dict(date=self.days[-2],codes=self.codes,version=VERSION,mode="cash",targets=[],remaining=0)
        prices = np.full((20,7),10.)
        floor = np.full((20,7),2e8)
        cap = floor.copy()
        floor[:,1:3] = 9e7
        self.prior = dict(codes=self.codes,dates=self.days[:-1],close=prices,reference=prices,turnover=floor,upper=cap)
        stamp = self.days[-1]+"T10:00:00+08:00"
        self.quote = dict(codes=self.codes,time=stamp,bar_times=[stamp]*7,reference=[10]*7,close=[10.4]+[10]*6,
                          complete=True,volume=[1]*7)

    def call(self,lookup):
        return resolve(self.codes,self.days,self.prior,self.state,self.quote,lookup)

    def test_nested(self):
        def lookup(c,d):
            return dict(code=c,day=d,amount=9e7 if c=="600000" else 1e8)
        state,trace = self.call(lookup)
        self.assertEqual(state["targets"],self.codes[2:])
        self.assertEqual(len({(r["code"],r["day"]) for r in trace}),len(trace))
        self.assertTrue(all(r["day"]<self.days[-1] for r in trace))
        self.assertEqual(self.prior["turnover"][0,1],9e7)
        self.assertEqual(self.state["mode"],"cash")

    def test_invalid(self):
        for value in [None,-1,1e7,3e8,float("nan"),True]:
            with self.assertRaises(ValueError):
                self.call(lambda c,d:dict(code=c,day=d,amount=value))
        for fn in [lambda c,d:None,lambda c,d:dict(code="600005",day=d,amount=1e8),
                   lambda c,d:dict(code=c,day=self.days[-1],amount=1e8)]:
            with self.assertRaises(ValueError):
                self.call(fn)

    def test_no_signal(self):
        self.quote["close"][0]=10
        state,trace = self.call(lambda c,d:self.fail("unexpected lookup"))
        self.assertEqual(trace,[])
        self.assertEqual(state["mode"],"cash")

    def test_hold(self):
        self.state.update(mode="dip",remaining=5,targets=self.codes[1:6])
        state,trace = self.call(lambda c,d:self.fail("unexpected lookup"))
        self.assertEqual(state["remaining"],4)
        self.assertEqual(state["targets"],self.state["targets"])
        self.assertEqual(trace,[])


if __name__=="__main__":
    unittest.main()
