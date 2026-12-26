# 离线合成检查 python Stragety/Impulse/test_diversification139.py。见 V139.md。
from types import SimpleNamespace
import unittest
import numpy as np
import pandas as pd
from Impulse_v139_diversification import breadth,decisions
from order_guard import start
from buffered_core import batch


class Diversification(unittest.TestCase):
    def test_independent_and_identical(self):
        x = np.tile(np.eye(5),(4,1))
        x[10:] *= -1
        self.assertAlmostEqual(breadth(x),5.)
        self.assertAlmostEqual(breadth(np.repeat(x[:,:1],5,axis=1)),1.)
        with self.assertRaises(ValueError):
            breadth(x[:-1])
        with self.assertRaises(ValueError):
            breadth(np.zeros_like(x))

    def test_no_future_peek(self):
        codes = ["600001","600002","600003","600004","600005"]
        dates = pd.date_range("2024-06-01",periods=23)
        close = np.tile(np.arange(23)[:,None]+50.,(1,5))
        m = SimpleNamespace(codes=codes,days=dates,close=close,reference=np.full_like(close,50.))
        day = str(dates[20].date())
        labels = {str(d.date()):dict(mode="dip",event=day,targets=codes) for d in dates[20:]}
        first = decisions(m,labels)
        m.close[20:] = np.nan
        self.assertEqual(first,decisions(m,labels))
        self.assertEqual(list(first[0]["conditional"].values()),[.5,.5,.5])

    def test_held_value_and_empty_budget(self):
        codes = ["600001","600002","600003","600004","600005"]
        day = "2024-01-05"
        quotes = {c:dict(code=c,day=day,minute=36,close=10.,volume=100000,reference=10.) for c in codes}
        for n,expected in [(0,15000.),(1000,5000.),(1600,0.)]:
            state = start(day,30000.-10*n,{"600001":n} if n else {},codes,False)
            updated,requests = batch(state,38,codes,quotes,exposure=.5)
            self.assertAlmostEqual(sum(updated["budget"].values()),expected)
            if expected==0:
                self.assertFalse(requests)
        with self.assertRaisesRegex(ValueError,"stale holding"):
            quotes["600001"]["minute"] = 35
            batch(state,38,codes,quotes,exposure=.5)


if __name__=="__main__":
    unittest.main()
