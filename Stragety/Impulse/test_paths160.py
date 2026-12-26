# 离线验证 python Stragety/Impulse/test_paths160.py。年度分组与分叉状态隔离，见 V160.md。
import unittest
import pandas as pd
from branch_core import Branches,initial,patterns,split_point
from check_paths160 import stats


class Toy(Branches):
    def __init__(self):
        self.labels = ["001","010","100"]
        self.starts = [1,3,5]
        self.actual = "010"
        self.days = range(8)
        self.rows = []
        self.verified = 0
        self.stress = True
        self.m = type("M",(),{"pool":"synthetic"})()

    def advance(self,state,n,label,compare):
        if n in self.starts:
            k = self.starts.index(n)
            if label[k]=="1":
                state["cash"] -= n
                state["claims"][n] = n
                state["pos"]["X"] = state["pos"].get("X",0)+n
        state["nav"] = state["cash"]+sum(state["claims"].values())+state["pos"].get("X",0)
        state["days"] += 1
        self.verified += int(compare)


class PathTest(unittest.TestCase):
    def test_counts(self):
        events = pd.DataFrame(dict(day=["2022-02-08","2022-03-07","2023-03-07","2023-05-12","2023-12-05"],
                                   confirmed=[True,False,False,True,True],complete=[True]*4+[False]))
        labels,actual = patterns(events)
        self.assertEqual(labels,["0101","0110","1001","1010"])
        self.assertEqual(actual,"1001")

    def test_split_before_first_difference(self):
        self.assertEqual(split_point(["010","011"],[3,7,10],13),(10,1))
        self.assertEqual(split_point(["010","100"],[3,7,10],13),(3,1))
        self.assertEqual(split_point(["001"],[3,7,10],13),(13,None))

    def test_independent_paths(self):
        tree = Toy()
        results = tree.run()
        for row in results:
            state = initial()
            label = row["pattern"][1:]
            for i in tree.days:
                tree.advance(state,i,label,False)
            self.assertEqual(row["nav"],state["nav"])
            self.assertEqual(row["cash"],state["cash"])
            self.assertEqual(row["actual"],label==tree.actual)

    def test_unfinished_signal_retained(self):
        tree = Toy()
        tree.schedule = {0:(None,3,True),1:(0,2,False),2:(0,3,False),3:(0,4,False)}
        self.assertEqual(tree.decision(0,"010"),(1.,True))
        self.assertEqual(tree.decision(1,"100"),(.5,False))
        self.assertEqual(tree.decision(2,"100"),(1.,True))
        self.assertEqual(tree.decision(3,"100"),(1.,False))
        self.assertEqual(tree.decision(2,"010"),(.5,False))

    def test_ties_are_counted(self):
        group = pd.DataFrame(dict(actual=[True,False,False],nav=[3.,3.,4.],depth=[.2,.2,.3]))
        row = stats(group,"toy","synthetic",False)
        self.assertEqual(row["joint"],2)
        self.assertEqual(row["wealth"],3)
        self.assertEqual(row["near_dd"],2)


if __name__=="__main__":
    unittest.main()
