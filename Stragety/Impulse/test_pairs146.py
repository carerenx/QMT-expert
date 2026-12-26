# 离线测试 python Stragety/Impulse/test_pairs146.py。校验递补集合、遗漏及重复，见 V146.md。
from itertools import combinations
import unittest
import pandas as pd
from check_pairs146 import pair_lists,donor_lists


class Pairs(unittest.TestCase):
    def setUp(self):
        self.primary = ["%06d"%i for i in range(105)]
        self.outer = ["002466","600536","002400"]+["%06d"%i for i in range(200,211)]
        self.full = self.primary[:98]+self.outer[:7]
        self.pools = dict(combined=self.primary,turn7=sorted(self.full))

    def test_all_pairs(self):
        for a,b in combinations(self.outer[:7],2):
            self.pools["remove_"+a+"_"+b] = sorted(set(self.full+self.outer[7:9])-{a,b})
        frame = pd.DataFrame(self.pools)
        self.assertEqual(len(pair_lists(frame,self.primary,self.outer)),23)
        frame.iloc[0,3] = frame.iloc[1,3]
        with self.assertRaises(AssertionError):
            pair_lists(frame,self.primary,self.outer)

    def test_donors(self):
        for code in ("002466","600536"):
            left = sorted(set(self.full)-{"002400",code})
            name = "out_"+code+"_"
            self.pools[name+"none"] = left
            for a,b in combinations(self.outer[7:],2):
                self.pools[name+a+"_"+b] = sorted(left+[a,b])
        frame = pd.DataFrame({k:pd.Series(v) for k,v in self.pools.items()})
        self.assertEqual(len(donor_lists(frame,self.primary,self.outer)),46)
        frame.loc[103,"out_002466_none"] = "000999"
        with self.assertRaises(AssertionError):
            donor_lists(frame,self.primary,self.outer)


if __name__=="__main__":
    unittest.main()
