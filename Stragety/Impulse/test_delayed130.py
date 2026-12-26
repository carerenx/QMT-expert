# 离线合成测试 python Stragety/Impulse/test_delayed130.py。见 V130.md。
from types import SimpleNamespace
import numpy as np
import pandas as pd
import unittest
from Impulse_v130_delayed import session,DELAYS


class Delayed(unittest.TestCase):
    def setUp(self):
        self.codes = ["510300","600001","600002","600003","600004","600005"]
        self.index = {c:i for i,c in enumerate(self.codes)}
        self.bars = np.full((1,100,6,6),10.)
        self.bars[:,:,:,4] = 100000
        self.bars[:,:,:,5] = 1000000
        self.m = SimpleNamespace(codes=self.codes,days=pd.to_datetime(["2024-06-06"]),
                                 reference=np.full((1,6),10.),bars=self.bars,sell_tax=[.0005])

    def simulate(self,opening,targets,policy):
        return session(self.m,0,opening,targets,30000.,True,DELAYS[policy],self.index)

    def test_entry_snapshot_lost(self):
        self.bars[0,38:57,1,4] = 0
        for policy in ("base","detail"):
            account,orders,waiting,skipped = self.simulate({"600001":100},["600002"],policy)
            self.assertEqual(orders[0][1],59)
            self.assertEqual(skipped,policy=="detail")
            self.assertEqual("600002" in account["positions"],policy=="base")
            self.assertNotIn("600001",account["positions"])

    def test_other_name_waits(self):
        self.bars[0,41,1,1] = 10.4
        self.bars[0,39,2,4] = 0
        for policy,expected in (("base",42),("cancel",47),("long",52)):
            account,orders,waiting,skipped = self.simulate({},["600001","600002"],policy)
            self.assertEqual(orders[0][6],0)
            self.assertEqual(next(x[1] for x in orders if x[2]=="600002"),expected)
            self.assertFalse(skipped)
            self.assertEqual(len(account["positions"]),2)

    def test_sell_partial(self):
        self.bars[0,40,1,4] = 10000
        self.bars[0,40,1,5] = 100000
        account,orders,waiting,skipped = self.simulate({"600001":500},["600002"],"long")
        self.assertEqual([x[1] for x in orders],[40,51,60])
        self.assertEqual([x[6] for x in orders[:2]],[-100,-400])
        self.assertFalse(skipped)
        self.assertNotIn("600001",account["positions"])

    def test_all_drain_after_window(self):
        self.bars[0,39:58,1,4] = 0
        self.bars[0,60,1,1] = 10.4
        account,orders,waiting,skipped = self.simulate({},["600001"],"long")
        self.assertEqual(orders[0][1],60)
        self.assertEqual(account["orders"]["60/600001"]["final"],["canceled",0])
        self.assertFalse(account["positions"])


if __name__=="__main__":
    unittest.main()
