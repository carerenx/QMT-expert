# 离线测试 python Stragety/Impulse/test_influence155.py。逐轮恢复及隔离检查，见 V155.md。
from types import SimpleNamespace
import unittest
import pandas as pd
from Impulse_v155_influence import trial


class TrialTest(unittest.TestCase):
    def setUp(self):
        days = pd.bdate_range("2025-03-03",periods=24)
        self.plan = pd.DataFrame({"stock":["600001"]*12+["600002"]*12},index=days)
        self.conditional = self.plan.copy()
        self.conditional.iloc[6:12] = "cash"
        self.conditional.iloc[18:] = "cash"
        self.item = SimpleNamespace(first_exit=str(days[18].date()),end=str(days[23].date()))

    def test_undo_only_one(self):
        changed = trial(self.plan,self.conditional,self.item,False)
        self.assertTrue(changed.iloc[:18].equals(self.conditional.iloc[:18]))
        self.assertTrue(changed.iloc[18:].equals(self.plan.iloc[18:]))
        self.assertTrue(self.conditional.iloc[18:].eq("cash").all().all())

    def test_only_changes_one(self):
        changed = trial(self.plan,self.conditional,self.item,True)
        self.assertTrue(changed.iloc[:18].equals(self.plan.iloc[:18]))
        self.assertTrue(changed.iloc[18:].equals(self.conditional.iloc[18:]))
        self.assertTrue(self.plan.ne("cash").all().all())

    def test_reject_partial_window(self):
        with self.assertRaises(AssertionError):
            trial(self.plan.iloc[:-1],self.conditional.iloc[:-1],self.item,True)


if __name__=="__main__":
    unittest.main()
