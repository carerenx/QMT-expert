# 离线测试 python Stragety/Impulse/test_launch161.py。新启动、尾段信号和加仓边界，见 V161.md。
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import pandas as pd
from Impulse_v161_launch import variants
from restart_core import window


class LaunchTest(unittest.TestCase):
    def setUp(self):
        self.days = pd.bdate_range("2025-02-10",periods=18)
        self.names = ["600001","600002","600003","600004","600005"]
        self.plans = pd.DataFrame([self.names]*12+[self.names[::-1]]*3+[["cash"]*5]*3,index=self.days)
        self.signals = pd.DataFrame([dict(day=str(self.days[0].date()),mode="dip",picks=" ".join(self.names)),
                                     dict(day=str(self.days[12].date()),mode="jump",picks=" ".join(self.names[::-1]))])
        self.record = pd.DataFrame(dict(confirmed=[True],refill=[self.days[3]]),
                                   index=[str(self.days[0].date())])

    def test_start_mid_signal(self):
        experiment = window(self.plans,self.signals,self.days[1],self.days[-1])
        arms = variants(SimpleNamespace(),*experiment,self.record)
        self.assertTrue(experiment[0].iloc[:11].eq("cash").all().all())
        self.assertEqual(arms["confirmed"][1],set())

    def test_do_not_read_past_window(self):
        experiment = window(self.plans,self.signals,self.days[0],self.days[3])
        with patch("Impulse_v161_launch.recovery",side_effect=AssertionError("future")):
            arms = variants(SimpleNamespace(),*experiment,self.record)
        self.assertFalse(arms["fixed"][1])
        self.assertFalse(arms["confirmed"][1])

    def test_exactly_four_days(self):
        experiment = window(self.plans,self.signals,self.days[0],self.days[4])
        with patch("Impulse_v161_launch.recovery",return_value=.02):
            arms = variants(SimpleNamespace(),*experiment,self.record)
        self.assertEqual(arms["confirmed"][1],{self.days[3]})
        self.assertEqual(list(arms["confirmed"][0].values()),[.5,.5,.5,1.])
        self.assertEqual(list(arms["half"][0].values()),[.5]*4)

    def test_failed_rebound_never_expands(self):
        self.record["confirmed"] = False
        experiment = window(self.plans,self.signals,self.days[0],self.days[-1])
        with patch("Impulse_v161_launch.recovery",return_value=-.01):
            arms = variants(SimpleNamespace(),*experiment,self.record)
        self.assertEqual(arms["confirmed"][0],arms["half"][0])
        self.assertEqual(arms["fixed"][1],{self.days[3]})
        self.assertEqual(list(arms["confirmed"][0].values())[12:],[1.]*5)


if __name__=="__main__":
    unittest.main()
