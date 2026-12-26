# 离线合成检查 python Stragety/Impulse/test_window132.py。见 V132.md。
import unittest
from types import SimpleNamespace
import numpy as np
import pandas as pd
from exit_core import separate
from delayed_core import session,DELAYS


class Window(unittest.TestCase):
    def setUp(self):
        self.codes = ["510300","600001","600002","600003"]
        self.index = {c:i for i,c in enumerate(self.codes)}
        self.bars = np.full((1,100,4,6),10.)
        self.bars[:,:,:,4] = 100000
        self.bars[:,:,:,5] = 1000000
        self.m = SimpleNamespace(codes=self.codes,days=pd.to_datetime(["2024-06-06"]),
                                 reference=np.full((1,4),10.),bars=self.bars,sell_tax=[.0005])

    def simulate(self,targets,stress=True,empty=False):
        return session(self.m,0,{"600001":300,"600002":200},targets,30000.,stress,
                       DELAYS["long"],self.index,separate,lambda names:not empty or not names)

    def test_rotation(self):
        self.bars[0,38:58,1,4] = 0
        for empty in (False,True):
            account,orders,_,skipped = self.simulate(["600002","600003"],empty=empty)
            self.assertEqual([(o[1],o[2],o[6]) for o in orders],[] if empty else [(60,"600001",-300)])
            self.assertEqual(account["positions"]["600002"],200)
            self.assertNotIn("600003",account["positions"])
            self.assertEqual(skipped,not empty)

    def test_last_minute(self):
        for stress in (True,False):
            end = 96+3*stress
            self.bars[0,:,1,4] = 0
            self.bars[0,end-2:,1,4] = 100000
            account,orders,_,_ = self.simulate([],stress,True)
            self.assertEqual(orders[-1][1],end)
            self.assertFalse(account["positions"])
            self.bars[0,end-2,1,4] = 0
            account,_,_,_ = self.simulate([],stress,True)
            self.assertEqual(account["positions"],{"600001":300})

    def test_on_time(self):
        account,orders,_,skipped = self.simulate(["600002","600003"])
        self.assertEqual([o[1] for o in orders],[40,60])
        self.assertEqual(set(account["positions"]),{"600002","600003"})
        self.assertFalse(skipped)

    def test_pending_crosses_window(self):
        self.bars[0,38:57,1,4] = 0
        self.bars[0,59,1,4:] = [10000,100000]
        account,orders,_,skipped = self.simulate(["600002","600003"])
        self.assertEqual([(o[1],o[6]) for o in orders],[(59,-100),(70,-200)])
        self.assertEqual(account["positions"],{"600002":200})
        self.assertTrue(skipped)


if __name__=="__main__":
    unittest.main()
