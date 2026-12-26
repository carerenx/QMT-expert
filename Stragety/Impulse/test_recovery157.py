# 离线单元测试 python Stragety/Impulse/test_recovery157.py。预算、信号时间与追加窗口，见 V157.md。
from types import SimpleNamespace
import unittest
import numpy as np
import pandas as pd
from recovery_core import add_budget,budgets
from delayed_core import session,DELAYS
from rematch_core import Router

NAMES = ["600001","600002","600003","600004","600005"]


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        self.quotes = {c:dict(close=10.) for c in NAMES}
        self.days = pd.bdate_range("2025-02-10",periods=14)
        self.m = SimpleNamespace(days=self.days,codes=["510300"]+NAMES,close=np.full((14,6),10.),
                                 reference=np.full((14,6),10.),sell_tax=np.full(14,.0005),
                                 bars=np.full((14,115,6,6),10.))
        self.m.bars[:,:,:,4] = 100000.
        self.m.bars[:,:,:,5] = 1e6
        self.plans = pd.DataFrame([NAMES]*12,index=self.days[1:13])
        self.events = pd.DataFrame([dict(day=str(self.days[1].date()),mode="dip",picks=" ".join(NAMES))])

    def test_even_after_equal_holdings(self):
        actual = add_budget(15000.,dict.fromkeys(NAMES,200),NAMES,self.quotes)
        self.assertEqual(actual,dict.fromkeys(NAMES,3000.))

    def test_cannot_overweight(self):
        actual = add_budget(4000.,{NAMES[0]:1000},NAMES,self.quotes)
        self.assertEqual(actual[NAMES[0]],0.)
        self.assertAlmostEqual(sum(actual.values()),4000.)
        self.assertAlmostEqual(actual[NAMES[-1]],1000.)

    def test_empty_cash(self):
        self.assertEqual(sum(add_budget(0.,{},NAMES,self.quotes).values()),0.)

    def test_residual_not_eligible(self):
        with self.assertRaises(ValueError):
            add_budget(4000.,{"600099":100},NAMES,self.quotes)

    def test_no_future_bars(self):
        self.m.close[3,0] = 10.01
        arms,events = budgets(self.m,self.plans,self.events)
        self.assertEqual(arms["confirmed"][1],{self.days[4]})
        self.assertEqual(list(arms["confirmed"][0].values()),[.5]*3+[1.]*9)
        self.m.close[4:] = np.nan
        self.m.reference[4:] = np.nan
        self.m.bars[4:] = np.nan
        later,inputs = budgets(self.m,self.plans,self.events)
        self.assertEqual(arms,later)
        self.assertTrue(events.equals(inputs))

    def test_flat_ex_date(self):
        self.m.reference[3,0] = 9.
        self.m.close[3,0] = 9.
        arms,events = budgets(self.m,self.plans,self.events)
        self.assertFalse(events.confirmed.iloc[0])
        self.assertEqual(arms["confirmed"],arms["half"])

    def test_top_up_only_with_remaining_cash(self):
        old = dict.fromkeys(NAMES,100)
        idx = {c:j for j,c in enumerate(self.m.codes)}
        router = Router(10,early=True)
        account,book,waiting,skipped = session(self.m,4,{},NAMES,6000.,True,DELAYS["long"],idx,
                                                 router=router,refill=old)
        self.assertEqual(old,dict.fromkeys(NAMES,100))
        self.assertEqual(len(book),5)
        self.assertTrue(all(row[1]==41 and row[3]==1 and row[6]==100 for row in book))
        self.assertEqual(account["positions"],dict.fromkeys(NAMES,100))
        self.assertGreater(account["cash"],0.)
        self.assertFalse(skipped)

    def test_no_lots_below_threshold(self):
        idx = {c:j for j,c in enumerate(self.m.codes)}
        old = dict.fromkeys(NAMES,100)
        account,book,waiting,skipped = session(self.m,4,{},NAMES,5000.,True,DELAYS["long"],idx,
                                                 router=Router(10,early=True),refill=old)
        self.assertEqual(account["cash"],5000.)
        self.assertFalse(book)


if __name__=="__main__":
    unittest.main()
