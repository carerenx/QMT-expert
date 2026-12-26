# 离线测试 python Stragety/Impulse/test_pause122.py。仅合成输入，见 V122.md。
import unittest
from types import SimpleNamespace
import numpy as np
import pandas as pd
from Impulse_v122_pause import schedules


class Pause(unittest.TestCase):
    def setUp(self):
        m = SimpleNamespace(pool="test")
        m.codes = ["510300"]+[f"600{i:03}" for i in range(8)]
        m.days = pd.bdate_range(end="2026-08-06",periods=36)
        m.reference = np.full((36,9),10.)
        m.close = m.reference.copy()
        m.amount = pd.DataFrame(np.full((36,9),1e8))
        m.bars = np.full((36,31,9,6),10.)
        m.bars[21,30,0,3] = 9.5
        m.bars[22,30,0,3] = 10.4
        self.m = m

    def test_unrelated(self):
        self.m.bars[21,30,8,4] = 0
        plans,events = schedules(self.m)
        np.testing.assert_array_equal(plans["base"],plans["key"])
        self.assertEqual(events.paused.sum(),1)
        self.assertTrue((plans["all"][21]==-1).all())

    def test_separate_clocks(self):
        self.m.bars[21,30,1,4] = 0
        plans,events = schedules(self.m)
        self.assertEqual(events.paused.sum(),3)
        self.assertTrue((plans["key"][21]==-1).all())
        self.assertEqual(list(plans["key"][22]),[1,2,3,4,5])
        self.assertTrue((plans["key"][25]==-1).all())
        self.assertTrue((plans["overnight"][21]==-1).all())
        self.assertEqual(list(plans["overnight"][32]),[2,3,4,5,6])
        self.assertTrue((plans["overnight"][33]==-1).all())

    def test_ineligible(self):
        self.m.bars[21,30,1,4] = 0
        self.m.bars[21,30,1,3] = 9.
        plans,events = schedules(self.m)
        self.assertEqual(events.paused.sum(),1)
        self.assertEqual(list(plans["key"][21]),[2,3,4,5,6])

    def test_zero_etf(self):
        self.m.bars[21,30,0,4] = 0
        with self.assertRaises(AssertionError):
            schedules(self.m)
