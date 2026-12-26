# 离线测试 python Stragety/Impulse/test_midpoint154.py。合成半程退出与截止时点，见 V154.md。
from types import SimpleNamespace
import unittest
import numpy as np
import pandas as pd
from Impulse_v154_midpoint import alternatives,index_change


class Halfway(unittest.TestCase):
    def setUp(self):
        calendar = pd.bdate_range("2025-03-03",periods=17)
        self.m = SimpleNamespace(days=calendar,codes=["510300"],close=np.full((17,1),10.),
                                 reference=np.full((17,1),10.),bars=np.full((17,31,1,5),10.))
        self.names = ["600001","600002","600003","600004","600005"]
        self.plans = pd.DataFrame([self.names]*12+[self.names[::-1]]*3+[["cash"]*5],index=calendar[1:])
        self.day = str(calendar[1].date())
        self.signals = pd.DataFrame([dict(day=self.day,mode="dip",picks=" ".join(self.names)),
                                     dict(day=str(calendar[13].date()),mode="jump",picks=" ".join(self.names[::-1]))])

    def build(self):
        return alternatives(self.m,self.plans,self.signals)[0]

    def test_down_at_sixth_close(self):
        self.m.close[6,0] = 9.
        arms = self.build()
        self.assertEqual(arms["fixed"].values.tolist(),arms["conditional"].values.tolist())
        self.assertTrue(arms["base"].equals(self.plans))
        self.assertTrue(arms["conditional"].iloc[:6].equals(self.plans.iloc[:6]))
        self.assertTrue((arms["conditional"].iloc[6:12]=="cash").all().all())
        self.assertTrue(arms["conditional"].iloc[12:].equals(self.plans.iloc[12:]))

    def test_future_cannot_change_exit(self):
        self.m.close[6,0] = 9.99
        before = self.build()
        self.m.close[7:,0] = 20.
        self.m.reference[7:,0] = 9.
        self.m.bars[7:] = np.nan
        after = self.build()
        self.assertTrue(before["conditional"].equals(after["conditional"]))

    def test_no_exit_on_flat_after_ex_date(self):
        self.m.reference[4:,0] = 9.
        self.m.close[4:,0] = 9.
        self.assertAlmostEqual(index_change(self.m,self.day),0.)
        self.assertTrue(self.build()["conditional"].equals(self.plans))

    def test_initial_snapshot_is_1000(self):
        self.m.bars[1,30,0,3] = 11.
        self.assertAlmostEqual(index_change(self.m,self.day),10/11-1)
        self.m.bars[1,30,0,4] = 0.
        with self.assertRaises(AssertionError):
            self.build()

    def test_truncated_end(self):
        arms,half,rows = alternatives(self.m,self.plans.iloc[:7],self.signals.iloc[:1])
        self.assertFalse(rows.complete.iloc[0])
        self.assertTrue((arms["fixed"].iloc[-1]=="cash").all())
        self.assertTrue(arms["conditional"].equals(self.plans.iloc[:7]))
        self.assertEqual(set(half.values()),{.5})


if __name__=="__main__":
    unittest.main()
