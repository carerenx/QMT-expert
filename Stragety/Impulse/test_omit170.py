# 离线合成核验 python Stragety/Impulse/test_omit170.py。无实盘入口，见V170.md。
import unittest
import pandas as pd
from omission_core import exclude


class OmitTest(unittest.TestCase):
    def setUp(self):
        self.order = {"2021-01-04":list("abcdefg"),"2021-01-08":list("cfadebg")}
        self.rounds = [("2021-01-04","jump",0,3,3),("2021-01-08","dip",4,2,12)]
        days = pd.bdate_range("2021-01-04",periods=6)
        self.plans = pd.DataFrame([list("abcde")]*3+[["cash"]*5]+[list("cfade")]*2,index=days)
        self.sample = (self.plans,dict.fromkeys(days,1.),self.rounds)

    def test_omit_repeat(self):
        before = self.plans.copy()
        experiment,edits = exclude(self.sample,self.order,{"a"})
        self.assertTrue(before.equals(self.plans))
        self.assertEqual(experiment[0].values.tolist(),[list("bcdef")]*3+[["cash"]*5]+[list("cfdeb")]*2)
        self.assertEqual([x["replacement"] for x in edits],["f","b"])

    def test_unchanged(self):
        experiment,edits = exclude(self.sample,self.order,{"g"})
        self.assertTrue(experiment[0].equals(self.plans))
        self.assertEqual(edits,[])

    def test_omit_rank_six_too(self):
        experiment,edits = exclude(self.sample,self.order,{"a","f"})
        self.assertEqual(experiment[0].iloc[0].tolist(),list("bcdeg"))
        self.assertEqual(edits[1]["replacement"],"b g")

    def test_too_few(self):
        with self.assertRaises(AssertionError):
            exclude(self.sample,self.order,set("abc"))


if __name__=="__main__":
    unittest.main()
