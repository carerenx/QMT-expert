# 离线核验 python Stragety/Impulse/test_groups159.py。合成分组和并列计数，见 V159.md。
from itertools import combinations
import unittest
import numpy as np
from Impulse_v159_groups import compare,assignments


class GroupTest(unittest.TestCase):
    def setUp(self):
        self.years = np.array([2021,2021,2022,2022,2022])
        self.flags = np.array([True,False,True,False,False])

    def test_all_groups_and_annual_groups(self):
        for annual,n in ((False,10),(True,6)):
            total,stream = assignments(self.years,self.flags,annual)
            self.assertEqual(total,n)
            choices = list(stream)
            self.assertEqual(len(set(choices)),n)
            target = {pair for pair in combinations(range(5),2)
                      if not annual or self.years[pair[0]]!=self.years[pair[1]]}
            self.assertEqual(set(choices),target)

    def test_all_ties(self):
        result = compare(np.ones(5),self.years,self.flags,False)
        self.assertEqual(result["ties"],10)
        self.assertEqual(result["share"],1.)

    def test_strictly_best(self):
        result = compare(np.array([7.,2.,8.,3.,1.]),self.years,self.flags,False)
        self.assertEqual(result["hits"],1)
        self.assertEqual(result["mean_hits"],1)
        self.assertAlmostEqual(result["observed"],5.5)

    def test_year_without_entry(self):
        active = np.array([False,False,True,False,True])
        n,stream = assignments(self.years,active,True)
        self.assertEqual(n,3)
        self.assertEqual(set(stream),{(2,3),(2,4),(3,4)})


if __name__=="__main__":
    unittest.main()
