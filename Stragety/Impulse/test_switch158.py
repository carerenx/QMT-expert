# 离线测试 python Stragety/Impulse/test_switch158.py。事件隔离和组内中位数，见 V158.md。
from types import SimpleNamespace
import unittest
import pandas as pd
from Impulse_v158_switch import switch
from check_switch158 import summarize


class SwitchTest(unittest.TestCase):
    def setUp(self):
        self.days = pd.bdate_range("2025-04-01",periods=20)
        self.limits = dict.fromkeys(self.days,.5)

    def test_skip_confirmed(self):
        d = self.days
        event = SimpleNamespace(refill=d[3],end=d[11],confirmed=True,complete=True)
        self.limits.update(dict.fromkeys(d[3:12],1.))
        changed,adds = switch(self.limits,{d[3],d[15]},event)
        self.assertEqual(set(changed.values()),{.5})
        self.assertEqual(adds,{d[15]})
        self.assertEqual(self.limits[d[3]],1.)

    def test_force_only_missing_window(self):
        d = self.days
        event = SimpleNamespace(refill=d[3],end=d[11],confirmed=False,complete=True)
        changed,adds = switch(self.limits,{d[15]},event)
        self.assertEqual(adds,{d[3],d[15]})
        self.assertEqual(list(changed.values()),[.5]*3+[1.]*9+[.5]*8)
        self.assertEqual(set(self.limits.values()),{.5})

    def test_inconsistent_reference_rejected(self):
        d = self.days
        event = SimpleNamespace(refill=d[3],end=d[11],confirmed=True,complete=True)
        with self.assertRaises(AssertionError):
            switch(self.limits,set(),event)

    def test_partial_window_excluded(self):
        rows = pd.DataFrame(dict(event=range(23),complete=[True]*22+[False],
                                 confirmed=[True]*10+[False]*12+[True],
                                 day12=[1]*10+[0]*12+[90],day13=[2]*10+[0]*12+[-99]))
        stats = summarize(rows)
        self.assertEqual(stats["min_drop"],2.)
        self.assertEqual(stats["day12"],1.)
        self.assertEqual(stats["reversals"],0)


if __name__=="__main__":
    unittest.main()
