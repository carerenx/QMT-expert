# 离线合成检查 python Stragety/Impulse/test_terminal137.py。见 V137.md。
import unittest
from collections import defaultdict
from types import SimpleNamespace
import numpy as np
import pandas as pd
from delayed_core import DELAYS,session
from exit_core import separate
from rematch_core import Router


class Terminal(unittest.TestCase):
    def setUp(self):
        self.codes = ["510300","600001","600002"]
        self.index = {c:j for j,c in enumerate(self.codes)}
        self.bars = np.full((1,126,3,6),10.)
        self.bars[:,:,:,4:] = [100000,1000000]
        self.m = SimpleNamespace(codes=self.codes,days=pd.to_datetime(["2024-07-05"]),
                                 reference=np.full((1,3),10.),bars=self.bars,sell_tax=[.0005])

    def replay(self,early):
        return session(self.m,0,{"600001":500},["600002"],30000.,True,DELAYS["long"],
                       self.index,separate,lambda names:not names,router=Router(1,early))

    def test_known_full_before_buy_open(self):
        self.bars[0,38:51,1,4:] = 0
        self.bars[0,53,1,4:] = [20000,200000]
        for early in (True,False):
            account,book,_,skipped = self.replay(early)
            self.assertEqual(skipped,not early)
            self.assertEqual([x[1] for x in book],[53,60] if early else [53])
            self.assertEqual("600002" in account["positions"],early)

    def test_detail_arrives_after_buy_open(self):
        self.bars[0,38:56,1,4:] = 0
        self.bars[0,58,1,4:] = [20000,200000]
        account,book,_,skipped = self.replay(True)
        self.assertTrue(skipped)
        self.assertFalse(account["positions"])
        self.assertEqual([x[1] for x in book],[58])

    def test_partial_still_waits(self):
        r = Router(1,True)
        r.begin(self.m,0,True,self.index)
        self.bars[0,40:42,1,4:] = [10000,100000]
        events = defaultdict(list)
        r.place(40,("s","600001",-1,300,10.),"strict",events)
        r.advance(41,events)
        self.assertEqual(events[51],[("s","canceled",200)])
        self.assertEqual([e[1] for e in events[42]],["trade"])


if __name__=="__main__":
    unittest.main()
