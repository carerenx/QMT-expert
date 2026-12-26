# 离线测试 python Stragety/Impulse/test_boundary143.py。仅测试成分互换和单轮对照，见 V143.md。
import unittest
import pandas as pd
from index_core import exchange,restore_one


class Boundary(unittest.TestCase):
    def test_swap_lowest_exclusive(self):
        ranking = pd.Index([str(i) for i in range(271)])
        old = list(ranking[:67])+["104"]+list(ranking[105:135])+[str(i) for i in range(300,307)]
        groups = exchange(dict(original=old,combined=list(ranking[:105])),ranking)
        self.assertEqual(set(groups["old_swap"])-set(old),set(ranking[97:104]))
        self.assertIn("104",groups["new_swap"])
        self.assertEqual(len(groups["new_swap"]),105)
        self.assertEqual(len(groups["minus"]),98)
        self.assertEqual(len(groups["plus"]),112)

    def test_restore_uses_sessions(self):
        days = pd.to_datetime(["2021-02-09","2021-02-10","2021-02-18","2021-02-19","2021-02-22"])
        a = pd.DataFrame([list("abcde")]*5,index=days)
        b = pd.DataFrame([list("ijklm")]*5,index=days)
        t = pd.DataFrame([dict(day="2021-02-10",picks="a b c d e",mode="jump")])
        ref = t.assign(picks="i j k l m")
        changed,events = restore_one(a,t,b,ref)
        self.assertEqual(changed[0].tolist(),list("aiiia"))
        self.assertTrue(events.equals(ref))
        self.assertTrue(a[0].eq("a").all())
        with self.assertRaises(AssertionError):
            restore_one(a,t,b,ref.assign(mode="dip"))


if __name__=="__main__":
    unittest.main()
