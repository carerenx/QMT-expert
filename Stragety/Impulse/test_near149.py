# 离线测试 python Stragety/Impulse/test_near149.py。验证同日拆单和净股数变化，见 V149.md。
import unittest
import pandas as pd
from check_near149 import differences,timing_gap


class Near(unittest.TestCase):
    def setUp(self):
        columns = ["date","code","qty","price","fee"]
        self.first = pd.DataFrame([["a","001",200,10.,5.]],columns=columns)
        self.second = pd.DataFrame([["a","001",100,10.,5.],["a","001",100,10.1,5.]],columns=columns)
        self.days = ["a","b","c"]

    def test_equal_position_different_cost(self):
        self.assertTrue(differences(self.first,self.second).empty)
        self.assertEqual(timing_gap(self.first,self.second,self.days).tolist(),[-15.]*3)

    def test_order_and_first_difference(self):
        self.second.loc[2] = ["c","004",100,2.,5.]
        self.second.loc[3] = ["b","002",300,1.,5.]
        changes = differences(self.first,self.second)
        self.assertEqual(changes.index.tolist(),[("b","002"),("c","004")])
        self.assertEqual(changes.base.tolist(),[0,0])
        self.assertEqual(changes.near.tolist(),[300,100])


if __name__=="__main__":
    unittest.main()
