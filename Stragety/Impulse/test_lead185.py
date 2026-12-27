# 离线合成核验 python Stragety/Impulse/test_lead185.py。见V185.md，无实盘入口。
import unittest
import numpy as np
from lead_order_core import lists,combine


class Lead(unittest.TestCase):
    def setUp(self):
        self.codes = ["510300","600010","600001","600002","600003"]
        self.ref = np.full((20,5),10.)
        self.px = self.ref.copy()

    def test_ties_keep_order(self):
        self.px[:,0] = 11.
        result = lists(self.codes,self.px,self.ref,1)
        self.assertEqual(result["jump"],self.codes[1:])
        self.assertEqual(combine(result,2),self.codes[1:3])

    def test_invisible_dates(self):
        self.px[:10,-1] = 10.8
        self.px[10:,2] = 10.5
        self.px[18:,3] = 9.4
        last = lists(self.codes,self.px,self.ref,11)
        self.assertEqual(last["jump"][0],self.codes[2])
        self.assertEqual(last["dip"][0],self.codes[3])
        self.assertEqual(lists(self.codes,self.px,self.ref,1)["jump"][0],self.codes[-1])

    def test_exact_endpoint(self):
        self.px[12,2] = 10.6
        self.px[13,3] = 10.9
        self.assertEqual(lists(self.codes,self.px,self.ref,4)["jump"][0],self.codes[2])
        self.assertEqual(lists(self.codes,self.px,self.ref,5)["jump"][0],self.codes[3])

    def test_invalid_inputs(self):
        for k in (0,12,False):
            with self.assertRaises(ValueError):
                lists(self.codes,self.px,self.ref,k)
        self.px[-1,1] = float("nan")
        with self.assertRaises(ValueError):
            lists(self.codes,self.px,self.ref,3)

    def test_union(self):
        self.assertEqual(combine(dict(dip=list("abc"),jump=list("cba")),2),list("acb"))


if __name__=="__main__":
    unittest.main()
