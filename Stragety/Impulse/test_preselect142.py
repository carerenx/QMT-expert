# 仅离线测试 python Stragety/Impulse/test_preselect142.py。检查V142持有与交集，见 V142.md。
import unittest
import pandas as pd
from check_pool142 import labels,overlap


class Preselection(unittest.TestCase):
    def setUp(self):
        self.picks = "000001 000002 000003 000004 000005"
        self.signals = pd.DataFrame([dict(day="b",mode="jump",picks=self.picks,qualified=5)])
        self.cash = ["cash"]*5
        self.plans = pd.DataFrame([self.cash]+[self.picks.split()]*3+[self.cash],index=list("abcde"))

    def test_no_pretrigger_or_late_position(self):
        rows = labels(self.plans,self.signals)
        self.assertEqual([x["event"] for x in rows.values()],[None,"b","b","b",None])
        for day in ("a","e"):
            wrong = self.plans.copy()
            wrong.loc[day] = self.picks.split()
            with self.assertRaises(AssertionError):
                labels(wrong,self.signals)

    def test_twelve_sessions(self):
        plans = pd.DataFrame([self.picks.split()]*12+[self.cash],index=list("bcdefghijklmn"))
        rows = labels(plans,self.signals.assign(mode="dip"))
        self.assertEqual(sum(x["mode"]=="dip" for x in rows.values()),12)
        self.assertFalse(rows["n"]["targets"])

    def test_reject_mid_hold(self):
        invalid = pd.concat([self.signals,self.signals.assign(day="d")])
        with self.assertRaises(AssertionError):
            labels(self.plans,invalid)

    def test_relative_order_imposes_nested_shared_picks(self):
        b = self.signals.assign(picks="000001 000002 000003 000006 000007")
        shared = set(self.picks.split())
        result = overlap(dict(original=self.signals,combined=b),shared)
        self.assertEqual(result.matches.tolist(),[3])
        with self.assertRaises(AssertionError):
            overlap(dict(original=self.signals,combined=b),shared|{"000006"})

    def test_reject_mismatched_sessions(self):
        b = self.signals.assign(day="c")
        with self.assertRaises(AssertionError):
            overlap(dict(original=self.signals,combined=b),set(self.picks.split()))


if __name__=="__main__":
    unittest.main()
