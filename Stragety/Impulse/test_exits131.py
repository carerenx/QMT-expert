# 离线合成检查 python Stragety/Impulse/test_exits131.py。见 V131.md。
import unittest
from types import SimpleNamespace
import numpy as np
import pandas as pd
from delayed_core import session,DELAYS
from Impulse_v131_exits import separate,audit
from order_guard import start,prepare,report


class Exits(unittest.TestCase):
    def setUp(self):
        self.codes = ["510300","600001","600002","600003","600004","600005"]
        self.day = "2024-06-06"
        self.index = {c:j for j,c in enumerate(self.codes)}
        self.bars = np.full((1,100,6,6),10.)
        self.bars[:,:,:,4] = 100000
        self.bars[:,:,:,5] = 1000000
        self.m = SimpleNamespace(codes=self.codes,days=pd.to_datetime([self.day]),
                                 reference=np.full((1,6),10.),bars=self.bars,sell_tax=[.0005])

    def test_partial_sale_blocks_only_own_name(self):
        self.bars[0,40,1,4] = 10000
        self.bars[0,40,1,5] = 100000
        self.bars[0,38,2,4] = 0
        for rule,minutes in [(None,[40,51,51,60]),(separate,[40,41,51,60])]:
            account,orders,waiting,skipped = session(self.m,0,{"600001":500,"600002":200},["600003"],
                                                     30000.,True,DELAYS["long"],self.index,rule)
            self.assertEqual([o[1] for o in orders],minutes)
            self.assertEqual([o[6] for o in orders if o[2]=="600001"],[-100,-400])
            self.assertEqual(set(account["positions"]),{"600003"})

    def test_pending_buy_stops(self):
        state = start(self.day,30000.,{},["600002"],True)
        prepare(state,"40/600002","600002",1,100,10.)
        with self.assertRaisesRegex(ValueError,"unresolved"):
            separate(state,41,self.codes,{})

    def test_cancel_failure(self):
        state = start(self.day,30000.,{"600001":500,"600002":200},[],True)
        prepare(state,"40/600001","600001",-1,500,10.)
        report(state,"40/600001","cancel_failed")
        quote = dict(code="600002",day=self.day,minute=46,reference=10.,close=10.,volume=100000)
        changed,orders = separate(state,48,self.codes,{"600002":quote})
        self.assertEqual([r[1] for r in orders],["600002"])
        self.assertEqual(len(state["orders"]),1)
        self.assertEqual(len(changed["orders"]),2)

    def test_audit_rejects_overlap(self):
        a = dict(date=self.day,minute=40,code="600001",side=-1,qty=-100,submit=500)
        for b in (dict(a,minute=46),dict(a,minute=47,code="600002",side=1)):
            with self.assertRaises(AssertionError):
                audit(pd.DataFrame([a,b]),"long")


if __name__=="__main__":
    unittest.main()
