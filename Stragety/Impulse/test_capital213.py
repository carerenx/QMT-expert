"""Cash starts and matched pair tests. No market access."""
import unittest
import pandas as pd
from capital_window_core import CUT,END,FIRST,compare,windows


class Accounts(unittest.TestCase):
    def test_separate(self):
        days = pd.bdate_range("2020-09-01",END)
        firsts = [str(y)+"-01-06" for y in range(2021,2027)]
        dates = [f"{y}-01-{i:02}" for y in range(2021,2027) for i in range(6,16)]
        rows = list(windows(days,dates))
        self.assertEqual(rows[0],("continuous",FIRST,END))
        self.assertEqual([x[1] for x in rows[1:]],firsts)
        self.assertEqual(rows[-1][2],CUT)
        with self.assertRaises(AssertionError):
            list(windows(days,dates[::-1]))

    def test_scope(self):
        ref = dict(pool="original",rule="strict",capital=30000,period="2025",first="2025-01-06",
                   last="2025-12-31",new=10,settled=True,gain=.1,minute_dd=.12,missing=5,
                   complete=8,fees=100.,stranded=0)
        alt = dict(ref,pool="turn7",gain=.12,minute_dd=.11,settled=False)
        pair = compare(pd.DataFrame([alt,ref])).iloc[0]
        self.assertAlmostEqual(pair.change_gain,.02)
        self.assertTrue(pair.both_improve)
        self.assertFalse(pair.both_settled)
        for change in (dict(new=9),dict(first="2025-01-07"),dict(capital=50000)):
            with self.assertRaises(AssertionError):
                compare(pd.DataFrame([ref,dict(alt,**change)]))
