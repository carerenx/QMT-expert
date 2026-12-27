"""Synthetic checks for the withdrawal timing and causal decomposition."""
from collections import defaultdict
from types import SimpleNamespace
import unittest
import numpy as np
import pandas as pd
from Impulse_v205_attribution import explain
from paper_session_core import session
from rematch_core import Router


class Cancel(unittest.TestCase):
    def test_decomposition(self):
        for b,p,v,both,name in ((1,1,1,1,"same"),(1,1,2,2,"volume"),(1,2,1,2,"price"),
                                (1,2,2,2,"either"),(1,2,3,1,"offset"),(1,2,3,4,"joint")):
            self.assertEqual(explain(b,p,v,both),name)

    def test_invalid(self):
        for window in (True,0.,-1,11):
            with self.assertRaisesRegex(ValueError,"residual window"):
                session(None,None,0,dict(day="2026-12-24"),{},rest_minutes=window)

    def test_unfilled_terminal_and_late_trade(self):
        m = SimpleNamespace(days=pd.DatetimeIndex(["2026-12-24"]),sell_tax=[.0005],
                            bars=np.zeros((1,241,1,6)),reference=np.array([[10.]]))
        m.bars[0,41,0] = [10,10.1,10,10,30000,301000]
        m.bars[0,42,0] = [10,10,9.99,10,30000,300000]
        for window in (0,10):
            router = Router(window,early=True)
            router.begin(m,0,True,{"600000":0})
            events = defaultdict(list)
            router.place(41,("41/600000","600000",1,200,10.),"strict",events)
            router.advance(42,events)
            self.assertEqual(events[42][0][1],"cancel_requested")
            if window==0:
                self.assertFalse(router.trades)
                self.assertEqual(events[52][0][1:3],("canceled",0))
            else:
                self.assertEqual(router.trades[0][3:5],(42,200))
                self.assertEqual(events[43][0][1:3],("filled",200))
                self.assertEqual(events[44][0][1],"trade")
