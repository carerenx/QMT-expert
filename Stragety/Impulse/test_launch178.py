# 离线合成核验 python Stragety/Impulse/test_launch178.py。无实盘入口，见V178.md。
import unittest
import pandas as pd
from restart_signal_core import launch,changes
from restart_core import window


class StartTest(unittest.TestCase):
    def setUp(self):
        self.dates = pd.bdate_range("2024-03-01",periods=17)
        self.events = {}
        for i in (0,1,2,3,4,6,15,16):
            day = str(self.dates[i].date())
            self.events[day] = dict(day=day,mode="dip" if i==3 else "jump",picks="a b c d e")

    def experiment(self,index):
        plans,signals = launch(self.dates,self.events,self.dates[index])
        return window(plans,signals,self.dates[0],self.dates[-1]+pd.Timedelta(days=1))

    def test_holding_cannot_break(self):
        variant = self.experiment(0)
        self.assertEqual([row[2] for row in variant[2]],[0,3,15])
        self.assertEqual([row[3] for row in variant[2]],[3,12,2])

    def test_start_reset(self):
        baseline = self.experiment(0)
        variant = self.experiment(1)
        self.assertEqual([row[2] for row in variant[2]],[1,4,15])
        self.assertTrue(variant[0].iloc[0].eq("cash").all())
        result = changes(baseline,variant)
        self.assertEqual(result["drop"],2)
        self.assertEqual(result["new"],2)
        self.assertEqual(result["days"],9)

    def test_no_early_takeover(self):
        experiment = self.experiment(8)
        self.assertEqual(experiment[2][0][2],15)
        self.assertEqual(experiment[0].iloc[:15].eq("cash").sum().sum(),75)


if __name__=="__main__":
    unittest.main()
