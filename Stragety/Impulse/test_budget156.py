# 离线测试 python Stragety/Impulse/test_budget156.py。合成窗口与预算独立性，见 V156.md。
import unittest
import pandas as pd
from Impulse_v156_budget import schedule,change


class BudgetTest(unittest.TestCase):
    def setUp(self):
        self.days = pd.bdate_range("2025-03-03",periods=28)
        self.signals = pd.DataFrame(dict(day=self.days[[0,12,15,27]],mode=["dip","jump","dip","dip"]))
        self.half,self.windows = schedule(self.days,self.signals)

    def test_no_jump_change(self):
        self.assertEqual(list(self.half.values()),[.5]*12+[1.]*3+[.5]*13)
        self.assertEqual(len(self.windows[self.days[-1]]),1)

    def test_restore_does_not_spill(self):
        new = change(self.half,self.windows[self.days[15]],False)
        self.assertEqual(list(new.values()),[.5]*12+[1.]*15+[.5])
        self.assertEqual(self.half[self.days[15]],.5)

    def test_one_reduction(self):
        new = change(self.half,self.windows[self.days[15]],True)
        self.assertEqual(list(new.values()),[1.]*15+[.5]*12+[1.])
        self.assertEqual(self.half[self.days[0]],.5)

    def test_overlapping_windows_fail(self):
        self.signals.loc[2,"day"] = self.days[11]
        with self.assertRaises(AssertionError):
            schedule(self.days,self.signals)


if __name__=="__main__":
    unittest.main()
