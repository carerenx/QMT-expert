# 离线合成核验 python Stragety/Impulse/test_tick175.py。无实盘入口，见V175.md。
from decimal import Decimal
import unittest
import pandas as pd
from check_tick175 import mode_at
from etf_tick_core import signals_for


class TickTest(unittest.TestCase):
    def test_boundary(self):
        unit = {9:1,2:1}
        for price in (".960","1.025"):
            self.assertEqual(mode_at(Decimal(price),unit,unit),"cash")
        self.assertEqual(mode_at(Decimal(".959"),unit,unit),"dip")
        self.assertEqual(mode_at(Decimal("1.026"),unit,unit),"jump")
        self.assertEqual(mode_at(Decimal("1"),{9:1,2:2},{9:2,2:1}),"dip")

    def test_carry(self):
        days = pd.bdate_range("2021-01-04",periods=7).strftime("%Y-%m-%d")
        table = {(d,0):dict(mode="jump",picks="a b c d e") for d in days}
        table[days[2],1] = dict(mode="cash",picks="")
        rows,signals,choice = signals_for(days,table,1,days[2])
        self.assertEqual(choice,[days[2],days[3],days[6]])
        self.assertEqual(len(signals),2)
        self.assertEqual(rows[:3],[["cash"]*5]*3)
        self.assertEqual(rows[3:],[list("abcde")]*4)


if __name__=="__main__":
    unittest.main()
