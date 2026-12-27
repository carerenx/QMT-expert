# 离线合成核验 python Stragety/Impulse/test_clock181.py。无实盘入口，见V181.md。
import unittest
from itertools import product
import pandas as pd
from clock_recovery_core import before,minimum,possible,step


def enumerate_states(values):
    result = set()
    for start in range(12):
        left = start
        for mode in values:
            if left:
                left -= 1
            elif mode=="dip":
                left = 11
            elif mode=="jump":
                left = 2
        result.add(left)
    return result


class RecoveryTest(unittest.TestCase):
    def test_all_quiet(self):
        self.assertEqual(minimum(["cash"]*10),(None,None))
        self.assertEqual(minimum(["cash"]*40),(11,0))

    def test_not_a_fixed_limit(self):
        self.assertEqual(minimum(["dip"]*300),(None,None))
        self.assertEqual(minimum(["jump"]*300),(None,None))

    def test_exhaustive_short_tail(self):
        for tail in product(["cash","dip","jump"],repeat=6):
            values = ["cash"]*11+list(tail)
            n,left = minimum(values)
            self.assertEqual(enumerate_states(values),{left})
            self.assertEqual(enumerate_states(values[-n:]),{left})
            self.assertGreater(len(enumerate_states(values[-n+1:])),1)

    def test_missing_not_cash(self):
        dates = pd.bdate_range("2024-05-07",periods=14).strftime("%Y-%m-%d").tolist()
        mapping = dict.fromkeys(dates[:-2],"cash")
        with self.assertRaisesRegex(ValueError,"unresolved"):
            before(dates[:-1],mapping,dates[-1])
        mapping[dates[-2]] = "jump"
        self.assertEqual(before(dates[:-1],mapping,dates[-1]),2)
        mapping[dates[-1]] = "cash"
        with self.assertRaisesRegex(ValueError,"unexpected"):
            before(dates[:-1],mapping,dates[-1])

    def test_gap_during_known_holding(self):
        values = ["cash"]*11+["dip","unknown","unknown"]
        self.assertEqual(possible(values),{9})
        self.assertEqual(possible(["cash"]*11+["unknown"]),{0,2,11})

    def test_untrusted_input(self):
        for states in ({False},{-1},{12},set()):
            with self.assertRaises(ValueError):
                step(states,"cash")
        with self.assertRaises(ValueError):
            step({0},"")


if __name__=="__main__":
    unittest.main()
