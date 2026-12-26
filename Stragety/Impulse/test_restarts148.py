# 离线测试 python Stragety/Impulse/test_restarts148.py。检验跨期信号、截尾和账户边界，见 V148.md。
from types import SimpleNamespace
import unittest
import pandas as pd
from delayed_core import run
from restart_core import window,empty_events


class Restarts(unittest.TestCase):
    def setUp(self):
        self.days = pd.date_range("2021-01-01",periods=25)
        self.group = list("abcde")
        self.cash = ["cash"]*5
        self.plans = pd.DataFrame([self.group]*3+[self.cash]*2+[self.group]*12+
                                  [self.cash]*5+[self.group]*3,index=self.days)
        self.signals = pd.DataFrame([dict(day="2021-01-"+d,mode=mode,picks="a b c d e")
                                     for d,mode in (("01","jump"),("06","dip"),("23","jump"))])

    def test_no_inherited_positions(self):
        p,caps,events = window(self.plans,self.signals,self.days[1],self.days[-1]+pd.Timedelta(days=1))
        self.assertTrue(p.iloc[:4].eq("cash").all().all())
        self.assertEqual([e[0] for e in events],["2021-01-06","2021-01-23"])
        self.assertEqual(sum(x==.5 for x in caps.values()),12)
        self.assertEqual(caps[self.days[-1]],1.)
        self.assertEqual(self.plans.iloc[1].tolist(),self.group)

    def test_boundary_signal_is_new(self):
        p,caps,events = window(self.plans,self.signals,self.days[5],self.days[6])
        self.assertEqual(p.iloc[0].tolist(),self.group)
        self.assertEqual(events[0][3:],(1,12))
        self.assertEqual(caps[self.days[5]],.5)

    def test_truncation_not_failure(self):
        daily = pd.DataFrame(dict(targets=[5]*5,missing=[5]*5))
        events = [("a","jump",0,3,3),("b","jump",3,2,3)]
        self.assertEqual(empty_events(daily,events),(1,["a"]))
        daily.loc[1,"missing"] = 4
        self.assertEqual(empty_events(daily,events),(1,[]))

    def test_calendar_and_capital_guards(self):
        with self.assertRaises(AssertionError):
            window(self.plans,self.signals,self.days[0],self.days[-1]+pd.Timedelta(days=2))
        mock = SimpleNamespace(codes=["510300"],days=self.days)
        for amount in (0,-1,float("nan")):
            with self.assertRaises(AssertionError):
                run(mock,True,"long",self.plans,None,capital=amount)
        with self.assertRaises(AssertionError):
            run(mock,True,"long",self.plans.iloc[1:].drop(self.days[3]),None,span=(self.days[1],self.days[-1]))


if __name__=="__main__":
    unittest.main()
