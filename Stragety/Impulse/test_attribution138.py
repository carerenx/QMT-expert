# 离线合成检查 python Stragety/Impulse/test_attribution138.py。见 V138.md。
import unittest
from types import SimpleNamespace
import numpy as np
import pandas as pd
from Impulse_v138_attribution import episode,contributions


class Attribution(unittest.TestCase):
    def test_high_and_recovery(self):
        nav = pd.Series([40000,40000,32000,35000,40000,39000],index=list("abcdef"))
        e = episode(nav)
        self.assertEqual((e["peak"],e["trough"],e["recovered"]),("b","c","e"))
        self.assertEqual(e["decline"],1)
        self.assertEqual(e["underwater"],3)
        self.assertAlmostEqual(e["dd"],-.20)

    def test_initial_peak_open(self):
        e = episode(pd.Series([29000,24000,28000]))
        self.assertEqual(e["peak"],"initial")
        self.assertEqual(e["recovered"],"open")
        self.assertEqual(e["underwater"],3)

    def test_dividend_split_and_residual(self):
        dates = pd.date_range("2024-01-01",periods=4)
        days = list(dates[1:].strftime("%Y-%m-%d"))
        c = "600001"
        m = SimpleNamespace(days=dates,codes=[c],close=np.array([[9.],[10.],[5.],[6.]]),
                            split=np.array([[1.],[1.],[2.],[1.]]),div=np.array([[0.],[0.],[.5],[0.]]))
        daily = pd.DataFrame(dict(nav=[29995.,30045.,30240.],cash=[28995.,28995.,30190.],
                                  due=[0.,50.,50.],stranded=[0,1,0]),index=days)
        labels = {d:dict(event=days[0],mode="dip",targets=[c] if i==0 else []) for i,d in enumerate(days)}
        fills = pd.DataFrame([(days[0],c,100,10.,5.),(days[2],c,-200,6.,5.)],
                             columns=["date","code","qty","price","fee"])
        x = contributions(m,daily,fills,labels)
        self.assertEqual(x.pnl.tolist(),[-5.,50.,195.])
        self.assertEqual(x.residual.tolist(),[False,False,True])
        self.assertAlmostEqual(np.exp(x.logpart.sum()),30240./30000.)
        daily.iloc[1,0] += 1.
        with self.assertRaises(AssertionError):
            contributions(m,daily,fills,labels)


if __name__=="__main__":
    unittest.main()
