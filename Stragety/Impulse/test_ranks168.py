# 合成检查 python Stragety/Impulse/test_ranks168.py。无实盘入口，见V168.md。
import unittest
import pandas as pd
from rank_control_core import alternate


class NamesTest(unittest.TestCase):
    def setUp(self):
        self.names = [str(600000+i) for i in range(18)]
        dates = pd.date_range("2025-06-01",periods=16)
        self.plans = pd.DataFrame([self.names[:5]]*12+[["cash"]*5]+[self.names[:5]]*3,index=dates)
        self.rounds = [("2025-06-01","dip",0,12,12),("2025-06-14","jump",13,3,3)]
        self.order = {x[0]:self.names for x in self.rounds}
        self.experiment = (self.plans,{},self.rounds)

    def test_mode(self):
        original = self.plans.copy()
        for rule in ["dip","jump","next","original"]:
            experiment,rows = alternate(self.experiment,self.order,rule,0,10)
            self.assertTrue(original.equals(self.plans))
            self.assertEqual(experiment[0].iloc[12].tolist(),["cash"]*5)
            for i,mode in enumerate(["dip","jump"]):
                first = 5 if rule in ("next",mode) else 0
                self.assertEqual(rows[i]["picks"].split(),self.names[first:first+5])
                self.assertEqual(rows[i]["overlap"],5-first)

    def test_random(self):
        _,a = alternate(self.experiment,self.order,"random",0,42)
        _,b = alternate(self.experiment,self.order,"random",0,42)
        _,c = alternate(self.experiment,self.order,"random",1,42)
        self.assertEqual(a,b)
        self.assertNotEqual(a,c)
        self.assertTrue(all(len(set(x["picks"].split()))==5 for x in a))

    def test_reject_shortlist(self):
        self.order["2025-06-01"] = self.names[:9]
        with self.assertRaises(AssertionError):
            alternate(self.experiment,self.order,"next",1,0)


if __name__=="__main__":
    unittest.main()
