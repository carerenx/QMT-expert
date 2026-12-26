# 离线测试 python Stragety/Impulse/test_budget147.py。验证V147起点与排序控制，见 V147.md。
from itertools import product
import unittest
import pandas as pd
from check_budget147 import compare_starts


class Starts(unittest.TestCase):
    def setUp(self):
        groups = product((0,1),("strict","sell"),(1,10),("half","lots"),("original","sorted"))
        self.table = pd.DataFrame([dict(key=k,rule=r,window=w,arm=b,sort=s,
                                        carry=110 if b=="lots" else 100,
                                        fresh=90 if b=="lots" else 100) for k,r,w,b,s in groups])

    def test_ratio(self):
        result = compare_starts(self.table)
        self.assertEqual(len(result),8)
        self.assertAlmostEqual(result.carry.mean(),.1)
        self.assertAlmostEqual(result.fresh.mean(),-.1)

    def test_no_unreported_sort_effect(self):
        self.table.loc[0,"fresh"] += 1
        with self.assertRaises(AssertionError):
            compare_starts(self.table)

    def test_missing_run(self):
        with self.assertRaises(AssertionError):
            compare_starts(self.table.iloc[:-1])


if __name__=="__main__":
    unittest.main()
