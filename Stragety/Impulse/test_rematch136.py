# 离线合成检查 python Stragety/Impulse/test_rematch136.py。见 V136.md。
from collections import defaultdict
from types import SimpleNamespace
import unittest
import pandas as pd
import numpy as np
from Impulse_v136_rematch import Router
from exit_core import separate
from delayed_core import session,DELAYS


class Rematch(unittest.TestCase):
    def setUp(self):
        self.codes = ["510300","600001","600002"]
        self.indices = {c:j for j,c in enumerate(self.codes)}
        self.bars = np.full((1,126,3,6),10.)
        self.bars[:,:,:,4:] = [100000,1000000]
        self.m = SimpleNamespace(codes=self.codes,days=pd.to_datetime(["2024-07-01"]),
                                 reference=np.full((1,3),10.),bars=self.bars,sell_tax=[.0005])

    def simulate(self,window,targets):
        self.router = Router(window)
        return session(self.m,0,{"600001":500},targets,30000.,True,DELAYS["long"],self.indices,
                       separate,lambda names:not names,router=self.router)

    def test_next_minute_reduces_retry(self):
        self.bars[0,40,1,4:] = [10000,100000]
        self.bars[0,41,1,4:] = [20000,200000]
        account,orders,_,_ = self.simulate(1,[])
        self.assertEqual([(x[1],x[4],x[6]) for x in orders],[(40,500,-300),(51,200,-200)])
        self.assertAlmostEqual(orders[0][8],5+3000*.00202)
        self.assertAlmostEqual(account["cash"],30000+5000-10-5000*.00202)
        self.assertFalse(account["positions"])

    def test_late_detail_prevents_retry(self):
        self.bars[0,40:50,1,4:] = 0
        self.bars[0,50,1,4:] = [10000,100000]
        self.bars[0,51,1,4:] = [10000,100000]
        account,orders,_,_ = self.simulate(10,[])
        self.assertEqual([(x[1],x[4]) for x in orders],[(40,500),(52,100),(54,300)])
        self.assertFalse(account["positions"])

    def test_terminal_before_last_fill_blocks_switch(self):
        self.bars[0,38:47,1,4:] = 0
        self.bars[0,49:59,1,4:] = 0
        account,orders,_,skipped = self.simulate(10,["600002"])
        self.assertEqual([(x[1],x[6]) for x in orders],[(49,-500)])
        self.assertEqual(self.router.trades[0][-1],61)
        self.assertFalse(account["positions"])
        self.assertTrue(skipped)

    def test_unknown_future_does_not_affect_queue(self):
        events = defaultdict(list)
        r = Router(1)
        r.begin(self.m,0,True,self.indices)
        self.bars[0,40,1,4:] = 0
        r.place(40,("x","600001",-1,200,10.),"strict",events)
        self.assertEqual(dict(events),{41:[("x","cancel_requested")]})
        self.bars[0,41,1] = [10.05,10.05,10.05,10.05,30000,301500]
        r.advance(41,events)
        self.assertEqual(events[43][0][4],10.05)
        self.assertEqual(events[51],[("x","filled",200)])

    def test_final_minute_drains_reports(self):
        self.bars[0,38:97,1,4:] = 0
        self.bars[0,99:109,1,4:] = 0
        account,orders,_,_ = self.simulate(10,[])
        self.assertEqual(orders[-1][1],99)
        self.assertEqual(self.router.trades[-1][-1],111)
        self.assertFalse(account["positions"])


if __name__=="__main__":
    unittest.main()
