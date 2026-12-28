# -*- coding: utf-8 -*-
# 离线测试 python -m unittest discover -s Stragety/Impulse -p "test_priority251.py"。见V251.md。
from types import SimpleNamespace
import unittest

import numpy as np
import pandas as pd

from capacity_priority_core import METHODS, align, ordinal, scores


class PriorityTests(unittest.TestCase):
    def test_time_boundaries(self):
        m = SimpleNamespace(codes=["510300", "600003", "600002", "600001"],
                            close=np.ones((24, 4)), amount=pd.DataFrame(np.ones((24, 4))),
                            bars=np.ones((24, 115, 4, 6)))
        m.bars[1:21, 38:40, 1:, 4] = [2., 1., 3.]
        m.amount.iloc[1:21, 1:] = [1., 2., 3.]
        m.bars[21, 25:30, 1:, 4] = [3., 1., 2.]
        expected = scores(m, 21)
        self.assertEqual(expected["clock"].tolist(), [2, 1, 3])
        self.assertEqual(expected["amount"].tolist(), [1, 2, 3])
        self.assertEqual(expected["morning"].tolist(), [3, 1, 2])
        m.bars[0] = np.nan
        m.bars[21, 30:] = np.nan
        m.bars[22:] = np.nan
        m.amount.iloc[21:] = np.nan
        m.close[21:] = np.nan
        after = scores(m, 21)
        for name in METHODS:
            np.testing.assert_array_equal(after[name], expected[name])
        m.bars[21, 25:30, 1:, 4] = [1., 3., 2.]
        changed = scores(m, 21)
        self.assertEqual(changed["morning"].tolist(), [1, 3, 2])
        for name in ("amount", "clock"):
            np.testing.assert_array_equal(changed[name], expected[name])

    def test_ties_and_no_data(self):
        ranks = ordinal(["600002", "600001", "600003"], np.ones(3))
        self.assertEqual(ranks.tolist(), [2, 1, 3])
        with self.assertRaises(AssertionError):
            ordinal(["000001", "000002"], np.array([1., np.nan]))

    def test_only_one_eligible_review_even_if_multiple_fail(self):
        frame = pd.DataFrame(dict(day=["2024-01-08"]*3, pool="test", code=["600001","600002","600003"],
                                  amount=[2,1,66], morning=[1,2,3], clock=[1,70,69]))
        targets = frame[["day","pool","code"]].assign(rule="strict", age=2, rest=10,
                                                       possible=[0,100,200], volume=20000, short=True)
        result = align(frame, targets)
        self.assertEqual(result.one_amount.tolist(), [True, False])
        self.assertEqual(result.one_clock.tolist(), [False, True])
        self.assertFalse(result.list_clock.any())


if __name__ == "__main__":
    unittest.main()
