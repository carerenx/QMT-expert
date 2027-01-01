# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_clock323.py
import unittest

import pandas as pd

import clock323 as c


class Morning(unittest.TestCase):
    def test_labels_and_quotes(self):
        index = pd.date_range(c.TARGET+" 09:30", periods=31, freq="min")
        frame = pd.DataFrame(dict(symbol="000001", exchange="SZ", open=8, high=9, low=7,
                                  close=8., volume=1, turnover=8), index=index)
        self.assertEqual(c.morning(frame, "000001").shape, (31, 6))
        with self.assertRaises(AssertionError):
            c.morning(frame.iloc[1:], "000001")
        with self.assertRaises(AssertionError):
            c.morning(frame, "600000")
        frame.loc[index[-1], "high"] = 7
        with self.assertRaises(AssertionError):
            c.morning(frame, "000001")

    def test_no_future_in_early_rank(self):
        small = [(10, 10, 1e8)]*10
        large = [(11, 10, 1e8)]*10
        history = {"a": small+large, "b": large+small}
        order = c.ranking(history, history, True)
        self.assertEqual(order["jump"], ["b", "a"])
        self.assertEqual(order, c.ranking(history, {"a": small, "b": large}, True))
        self.assertFalse(c.eligible(small, {"close": 10, "ref": 10, "volume": 0}))
